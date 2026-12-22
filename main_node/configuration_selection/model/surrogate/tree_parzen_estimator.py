# BSD 3-Clause License

# Copyright (c) 2017-2018, ML4AAD
# All rights reserved.

# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:

# * Redistributions of source code must retain the above copyright notice, this
#   list of conditions and the following disclaimer.

# * Redistributions in binary form must reproduce the above copyright notice,
#   this list of conditions and the following disclaimer in the documentation
#   and/or other materials provided with the distribution.

# * Neither the name of the copyright holder nor the names of its
#   contributors may be used to endorse or promote products derived from
#   this software without specific prior written permission.

# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
# FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
# DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
# SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
# CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
# OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
# OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

import pandas as pd
import numpy as np
import statsmodels.api as sm
from statsmodels.nonparametric import kernels
from typing import Dict, List, Optional, Tuple

from core_entities.search_space import (
    NominalHyperparameter,
    NumericHyperparameter,
    OrdinalHyperparameter
)
from core_entities.objectives import Criterion, Objectives
from configuration_selection.model.surrogate.surrogate_abs import Surrogate


class TreeParzenEstimator(Surrogate):

    class KDEWithLevels(sm.nonparametric.KDEMultivariate):
        """
        statsmodels' multivariate kernel density estimator, told the number of levels of each column: the kernel of an
        unordered column gives every level its share, the levels its data does not hold too.
        """
        def __init__(self, data: pd.DataFrame, var_type: str, num_levels: np.ndarray, bw: str):
            """
            :param num_levels: the number of levels of each column, 0 for a continuous one.
            """
            super().__init__(data=data, var_type=var_type, bw=bw)
            self.num_levels = np.asarray(num_levels)

        def pdf(self, data_predict=None) -> np.ndarray:
            """
            statsmodels' generalized product kernel estimator, with each unordered column's number of levels.
            :param data_predict: the points to evaluate, one per row; the data the estimator was fitted on if None.
            :return: the density at each point.
            """
            points = self.data if data_predict is None else np.asarray(data_predict, dtype=float).reshape(-1, self.k_vars)
            continuous = np.array([var_type == "c" for var_type in self.var_type])
            densities = []
            for point in points:
                kernel_values = np.empty(self.data.shape)
                for i, var_type in enumerate(self.var_type):
                    if var_type == "c":
                        kernel_values[:, i] = kernels.gaussian(self.bw[i], self.data[:, i], point[i])
                    elif var_type == "o":
                        kernel_values[:, i] = kernels.wang_ryzin(self.bw[i], self.data[:, i], point[i])
                    else:
                        kernel_values[:, i] = kernels.aitchison_aitken(self.bw[i], self.data[:, i], point[i],
                                                                       num_levels=self.num_levels[i])
                densities.append(kernel_values.prod(axis=1).sum() / np.prod(self.bw[continuous]) / self.nobs)
            return np.squeeze(densities)

    def __init__(self, surrogate_description: Dict, region: Tuple, objectives: Objectives):
        super().__init__(surrogate_description, region, objectives)
        self.objective = next(iter(self.objectives))  # TPE is always single-objective
        self.min_bandwidth = surrogate_description["Instance"][self.feature_name]["Parameters"]["min_bandwidth"]
        self.random_fraction = surrogate_description["Instance"][self.feature_name]["Parameters"]["random_fraction"]
        self.top_n_percent = surrogate_description["Instance"][self.feature_name]["Parameters"]["top_n_percent"]
        self.model = {}

    def output_criteria(self) -> Optional[Tuple[Criterion, ...]]:
        # the densities of the good and the bad group have no direction: an acquisition function must turn them into a score
        return None

    def create(self, features: pd.DataFrame, labels: pd.DataFrame) -> bool:
        is_built = False

        # Skip with predefined probability
        if np.random.rand() <= self.random_fraction:
            return is_built

        # 1. Check if enough data in model.
        min_points_in_model = len(features.keys()) + 1
        n_good = max(min_points_in_model, (self.top_n_percent * features.shape[0]) // 100)

        if len(features) < n_good * 2:
            return is_built

        transformed_features = self._transform_configuration(features)
        transformed_labels = self._transform_values_to_maximize(labels)
        transformed_labels.reset_index(inplace=True, drop=True)  # reindex, since transformation changes indices

        # the good observations are those with the highest labels, once oriented by their declared direction
        sorted_labels = transformed_labels.sort_values(by=transformed_labels.keys()[0], ascending=False)

        t_features_good = transformed_features.iloc[sorted_labels[:n_good].index]
        t_features_bad = transformed_features.iloc[sorted_labels[n_good:].index]

        var_type, num_levels = self._kernel_types_and_levels(transformed_features.columns.tolist())

        # a discrete kernel stays in its range up to (c - 1) / c of its c levels, where every level weighs the same
        discrete = np.array([kernel_type != "c" for kernel_type in var_type])
        max_bandwidths = np.full(len(var_type), np.inf)
        max_bandwidths[discrete] = (num_levels[discrete] - 1) / num_levels[discrete]

        # Bandwidth selection method. There are 3 possible variants:
        # 'cv_ml' - cross validation maximum likelihood
        # 'cv_ls' - cross validation the least squares, more expensive cross validation method
        # 'normal_reference' - default, quick, rule of thumb
        bw_estimation = 'normal_reference'

        good_kde = self.KDEWithLevels(t_features_good, var_type, num_levels, bw_estimation)
        bad_kde = self.KDEWithLevels(t_features_bad, var_type, num_levels, bw_estimation)

        good_kde.bw = np.minimum(np.clip(good_kde.bw, self.min_bandwidth, None), max_bandwidths)
        bad_kde.bw = np.minimum(np.clip(bad_kde.bw, self.min_bandwidth, None), max_bandwidths)

        self.model = {
            'good': good_kde,
            'bad': bad_kde
        }

        is_built = True
        return is_built

    def _kernel_types_and_levels(self, columns: List[str]) -> Tuple[str, np.ndarray]:
        """
        The kernel of each transformed column, from the parameter whose transformer wrote it.
        :param columns: the columns of the transformed configurations.
        :return: the kernel type of each column ('c' continuous, 'u' unordered, 'o' ordered) and its number of levels:
        the distinct values the parameter's transformer writes into it for the parameter's categories, with the inactive
        value where the transformer encodes it; 0 for a continuous column.
        """
        kernel_types = {}
        levels = {}
        for transformer, parameters in self.mapping_config_transformer_parameter.items():
            for hp in parameters:
                if hp.name not in transformer.mapping_old_new_features:
                    continue  # the configurations do not hold the parameter
                hp_columns = transformer.mapping_old_new_features[hp.name]
                if isinstance(hp_columns, str):
                    hp_columns = [hp_columns]
                if isinstance(hp, NumericHyperparameter):
                    for column in hp_columns:
                        kernel_types[column] = 'c'
                        levels[column] = 0
                    continue
                if isinstance(hp, NominalHyperparameter):
                    kernel_type = 'u'
                elif isinstance(hp, OrdinalHyperparameter):
                    kernel_type = 'o'
                else:
                    raise TypeError(f"Unknown type of Hyperparameter: {type(hp)}")
                categories = list(hp.categories)
                if hp.name in transformer.parameters_with_inactive_value:
                    categories.append(hp.inactive_value())
                encoded = transformer.transform(pd.DataFrame({hp.name: categories}))
                for column in hp_columns:
                    kernel_types[column] = kernel_type
                    levels[column] = encoded[column].nunique()
        for hp in self.region:
            # a numeric parameter without a transformer keeps its name as its column
            if isinstance(hp, NumericHyperparameter) and hp.name in columns and hp.name not in kernel_types:
                kernel_types[hp.name] = 'c'
                levels[hp.name] = 0
        unknown = [column for column in columns if column not in kernel_types]
        if unknown:
            raise ValueError(f"Could not derive the hyperparameter for the columns {unknown}")
        return "".join(kernel_types[column] for column in columns), np.array([levels[column] for column in columns])

    def predict(self, cfg: pd.Series, transform: bool = True) -> pd.DataFrame:
        if self.model == {}:
            return pd.DataFrame()
        # Series to Dataframe
        configuration = pd.DataFrame(columns=cfg.index)
        configuration.loc[0] = cfg.values

        if transform:
            transformed_configuration = self._transform_configuration(configuration)
        else:
            transformed_configuration = configuration

        # Get accumulated probabilities for provided vectors.
        good_pdf = self.model['good'].pdf
        bad_pdf = self.model['bad'].pdf

        predicted_probability_good = max(1e-32, good_pdf(transformed_configuration))
        predicted_probability_bad = max(1e-32, bad_pdf(transformed_configuration))

        result = pd.DataFrame({self.objective.name + "_probability_good": predicted_probability_good,
                               self.objective.name + "_probability_bad": predicted_probability_bad}, index=[0])

        return result

    def predict_batch(self, configurations: pd.DataFrame, transform: bool = True) -> pd.DataFrame:
        # KDEMultivariate.pdf() natively accepts a multi-row data_predict and returns one density per row
        # in a single call, so - like SklearnWrapper - this is a real vectorized call, not a loop over predict()
        if self.model == {}:
            return pd.DataFrame()

        configurations = configurations.reset_index(drop=True)

        if transform:
            transformed_configurations = self._transform_configuration(configurations)
        else:
            transformed_configurations = configurations

        good_pdf = self.model['good'].pdf
        bad_pdf = self.model['bad'].pdf

        # a single row gives a scalar, not an array of one density
        predicted_probability_good = np.maximum(np.atleast_1d(good_pdf(transformed_configurations)), 1e-32)
        predicted_probability_bad = np.maximum(np.atleast_1d(bad_pdf(transformed_configurations)), 1e-32)

        result = pd.DataFrame({
            self.objective.name + "_probability_good": predicted_probability_good,
            self.objective.name + "_probability_bad": predicted_probability_bad
        })

        return result
