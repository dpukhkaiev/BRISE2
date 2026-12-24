from configuration_selection.model.surrogate.sklearn_probabilistic_wrapper import SklearnProbabilisticWrapper


class SklearnBayesianRidge(SklearnProbabilisticWrapper):
    """
    sklearn's Bayesian ridge regression: a linear model whose weights and noise precision are fitted to the measurements.
    Its standard deviation includes the fitted noise.
    """
