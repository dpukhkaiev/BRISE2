import pandas as pd
from abc import ABC
from typing import Dict

from configuration_selection.model.value_transformer.value_transformer_abs import ValueTransformer
from core_entities.objectives import Objectives


class AcquisitionFunction(ValueTransformer, ABC):
    """
    A value transformer that scores candidates for the optimizer to rank. It keeps the measured results it receives in
    `measured_results`, which its `_transform` can compare candidates with; no rows before it receives any.
    """

    def __init__(self, value_transformer_description: Dict, objectives: Objectives):
        super().__init__(value_transformer_description, objectives)
        self.measured_results = pd.DataFrame()

    def receive_measured_results(self, measured_results: pd.DataFrame) -> None:
        """
        Takes the measured results of the surrogate the optimizer ranks for, before it ranks.
        :param measured_results: the results of the configurations the surrogate was built on, after its value
        transformers, a column per criterion.
        """
        self.measured_results = measured_results
