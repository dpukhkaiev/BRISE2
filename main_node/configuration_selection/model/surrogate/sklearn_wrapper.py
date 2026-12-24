import importlib
import pandas as pd
from typing import Dict, Tuple


from configuration_selection.model.surrogate.surrogate_abs import Surrogate
from core_entities.objectives import Objectives


class SklearnWrapper(Surrogate):
    def __init__(self, surrogate_description: Dict, region: Tuple, objectives: Objectives):
        super().__init__(surrogate_description, region, objectives)

        self.multi_objective = surrogate_description['Instance'][self.feature_name]['MultiObjective']

        full_path = surrogate_description['Instance'][self.feature_name]['Class']
        module_name, class_name = full_path.rsplit('.', 1)

        module = importlib.import_module(module_name)
        surrogate_class = getattr(module, class_name)

        parameters = surrogate_description['Instance'][self.feature_name].get('Parameters', {})
        self.surrogate_instance = surrogate_class(**self._model_arguments(parameters))

    def _model_arguments(self, parameters: Dict) -> Dict:
        """
        :param parameters: the product's parameters of the model.
        :return: the keyword arguments the model is constructed with.
        """
        return dict(parameters)

    def _create(self, features: pd.DataFrame, labels: pd.DataFrame) -> bool:

        transformed_features = self._transform_configuration(features)
        transformed_labels = self._transform_values(labels)

        self.surrogate_instance.fit(transformed_features, transformed_labels)
        return True

    def _predict(self, cfg: pd.Series, transform: bool = True) -> pd.DataFrame:
        # Series to Dataframe
        configuration = pd.DataFrame(columns=cfg.index)
        configuration.loc[0] = cfg.values

        if transform:
            transformed_configuration = self._transform_configuration(configuration)
        else:
            transformed_configuration = configuration

        return self._instance_predict(transformed_configuration)

    def _predict_batch(self, configurations: pd.DataFrame, transform: bool = True) -> pd.DataFrame:
        # a single call to the underlying sklearn model's predict() over all rows, instead of one call per row
        configurations = configurations.reset_index(drop=True)

        if transform:
            transformed_configurations = self._transform_configuration(configurations)
        else:
            transformed_configurations = configurations

        return self._instance_predict(transformed_configurations)

    def _instance_predict(self, configurations: pd.DataFrame) -> pd.DataFrame:
        """
        :param configurations: the transformed configurations, one per row.
        :return: the surrogate instance's prediction, one row per configuration, with a column per declared criterion.
        """
        predicted = self.surrogate_instance.predict(configurations)
        return pd.DataFrame(predicted, columns=[criterion.name for criterion in self.output_criteria()])

    def _transform_values(self, labels: pd.DataFrame) -> pd.DataFrame:
        # flatten labels to be 1d-array
        transformed_labels = super()._transform_values(labels)
        
        if isinstance(transformed_labels, pd.DataFrame) and transformed_labels.shape[1] == 1:
            return transformed_labels.iloc[:, 0].values.ravel()
            
        return transformed_labels