from abc import ABC
from typing import Dict

from configuration_selection.model.value_transformer.value_transformer_abs import ValueTransformer
from core_entities.objectives import Objectives


class AcquisitionFunction(ValueTransformer, ABC):
    def __init__(self, value_transformer_description: Dict, objectives: Objectives):
        super().__init__(value_transformer_description, objectives)
