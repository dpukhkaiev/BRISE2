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
from typing import Dict, Optional, Tuple

from configuration_selection.model.value_transformer.acquisition_function_abs import AcquisitionFunction
from core_entities.objectives import Criterion, Objectives


class TpeEi(AcquisitionFunction):
    def __init__(self, value_transformer_description: Dict, objectives: Objectives):
        super().__init__(value_transformer_description, objectives)

    def transform_criteria(self, criteria: Optional[Tuple[Criterion, ...]]) -> Tuple[Criterion, ...]:
        return (Criterion.derived("ratio", self.objectives, minimization=False),)

    def prepare(self, criteria: Optional[Tuple[Criterion, ...]], measured_results: pd.DataFrame) -> None:
        """
        Prepares nothing: the ratio is computed from the prediction alone.
        """
        pass

    def _transform(self, objective_function_values: pd.DataFrame,
                   criteria: Optional[Tuple[Criterion, ...]]) -> pd.DataFrame:
        names = objective_function_values.columns.tolist()
        good = None
        bad = None
        for name in names:
            if "probability_good" in name:
                good = objective_function_values[name].to_numpy(dtype=float)  # one value per configuration
                continue
            if "probability_bad" in name:
                bad = objective_function_values[name].to_numpy(dtype=float)
        if good is None or bad is None:
            raise ValueError("Check Tree Parzen Estimator implementation for output columns!")

        ratio = good / bad  # the higher, the better, whatever the direction of the objective

        result = pd.DataFrame({self.transform_criteria(None)[0].name: ratio})

        return result
