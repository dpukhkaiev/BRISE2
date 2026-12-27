import numpy as np
import pandas as pd

from configuration_selection.model.surrogate.surrogate_orchestrator import SurrogateOrchestrator
from core_entities.objectives import Objectives

OBJECTIVES = Objectives.from_description({"Y1": {"Name": "Y1", "DataType": "float", "Minimization": True,
                                                 "MinExpectedValue": 0, "MaxExpectedValue": float("inf")}})


def test_a_multi_armed_bandit_predicts_plus_infinity_for_a_category_it_has_not_tried(get_experiment):
    description, search_space = get_experiment(11)  # the bandit's region is the root, a categorical parameter
    region = search_space.regions[0]
    surrogate = SurrogateOrchestrator().get_surrogate(
        description["ConfigurationSelection"]["Predictor"]["Model_0"]["Surrogate"], region, OBJECTIVES)
    rng = np.random.default_rng(0)
    first = region[0]
    choices = {hp.name: hp.categories[:-1] if hp is first else hp.categories for hp in region}  # the first parameter never takes its last category
    features = pd.DataFrame({name: [categories[rng.integers(len(categories))] for _ in range(60)] for name, categories in choices.items()})
    assert surrogate.create(features, pd.DataFrame({"Y1": rng.uniform(0, 1, 60)}))
    configuration = pd.Series({hp.name: hp.categories[0] for hp in region})
    configuration[first.name] = first.categories[-1]

    predicted = surrogate.predict(configuration)

    assert predicted.iloc[0, 0] == np.inf
