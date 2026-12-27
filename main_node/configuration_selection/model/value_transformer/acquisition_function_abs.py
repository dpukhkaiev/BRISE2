import pandas as pd
from abc import ABC, abstractmethod
from typing import Optional, Tuple

from configuration_selection.model.value_transformer.value_transformer_abs import ValueTransformer
from core_entities.objectives import Criterion


class AcquisitionFunction(ValueTransformer, ABC):
    """
    A value transformer that scores candidates for the optimizer to rank. The optimizer prepares it for the surrogate it
    ranks for (`prepare`) before each optimization.
    """

    @abstractmethod
    def prepare(self, criteria: Optional[Tuple[Criterion, ...]], measured_results: pd.DataFrame) -> None:
        """
        Prepares the function to score candidates for the surrogate, from the criteria it declares and its measured
        results.
        :param criteria: the criteria the surrogate declares, with their directions; None if its columns have no
        rankable direction.
        :param measured_results: the results of the configurations the surrogate was built on, after its value
        transformers, a column per criterion.
        """
        pass
