from typing import Dict

from sklearn.gaussian_process.kernels import ConstantKernel, RBF, WhiteKernel

from configuration_selection.model.surrogate.sklearn_probabilistic_wrapper import SklearnProbabilisticWrapper


class SklearnGaussianProcess(SklearnProbabilisticWrapper):
    """
    sklearn's Gaussian process with a noise term: the kernel adds white noise, whose level is fitted with the other
    hyperparameters, and every objective is normalized before the fit, so that the kernel's bounds fit its scale. A
    process fitted to several objectives shares one kernel, its noise level included.
    """

    def _model_arguments(self, parameters: Dict) -> Dict:
        arguments = super()._model_arguments(parameters)
        arguments["kernel"] = ConstantKernel() * RBF() + WhiteKernel()
        arguments["normalize_y"] = True
        return arguments
