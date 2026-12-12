from typing import Dict, List, Optional, Union
import numpy as np

from transfer_learning.model_recommendation.model_recommendation_abs import ModelRecommendation
from transfer_learning.model_recommendation.metrics.metric_orchestrator import MetricOrchestrator
from core_entities.objectives import Objectives
from core_entities.search_space import SearchSpace, load_search_space


class DynamicModelRecommendation(ModelRecommendation):
    def __init__(self, experiment_description: Dict, experiment_id):
        super().__init__(experiment_description, experiment_id)
        recommendation_granularity_type = list(self.experiment_description["TransferLearning"]
                                               ["ModelRecommendation"][self.feature_name]["RecommendationGranularity"])[0]
        self.recommendation_granularity_value = (self.experiment_description["TransferLearning"]["ModelRecommendation"]
        [self.feature_name]["RecommendationGranularity"][recommendation_granularity_type]["Value"])
        self.threshold_type = (self.experiment_description["TransferLearning"]["ModelRecommendation"][self.feature_name]
        ["ThresholdType"])
        self.time_to_build_model_threshold = (self.experiment_description["TransferLearning"]["ModelRecommendation"]
        [self.feature_name]["TimeToBuildModelThreshold"])
        self.time_unit = (self.experiment_description["TransferLearning"]["ModelRecommendation"]
        [self.feature_name]["TimeUnit"])
        # metric orchestration
        metric_orchestrator = MetricOrchestrator()
        # single objective only, required by the feature model
        self.objective = next(iter(Objectives.from_description(experiment_description["Context"]["TaskConfiguration"]["Objectives"])))
        self.performance_metric = (metric_orchestrator.get_metric(self.experiment_description[
                                                                      "TransferLearning"]["ModelRecommendation"][
                                                                      self.feature_name]["PerformanceMetric"],
                                                                  self.objective.minimization))

        self.was_model_recommended = False

    def recommend_best_model(self, similar_experiments: List) -> Optional[Dict]:
        """
        Recommends the best of the available source models' combinations by time and quality criteria
        :return: the descriptions of the recommended models, {model name: {"Surrogate": ..., "Optimizer": ...}}, or None
        """
        if not self.was_model_recommended:
            current_iteration = (self.database.get_last_record_by_experiment_id("Experiment_state", self.experiment_id)[
                "Number_of_measured_configs"])

            if self.recommendation_granularity_value != np.inf:
                if current_iteration % self.recommendation_granularity_value != 0:
                    return None
            else:
                self.was_model_recommended = True
            experiments_with_model_metrics = []
            improvement_start_index = current_iteration
            improvement_end_index = current_iteration + self.recommendation_granularity_value
            multi_model = True
            time_start_index = current_iteration
            time_end_index = current_iteration + self.recommendation_granularity_value
            for experiment in similar_experiments:
                prediction_infos = [sample["prediction_info"] for sample in experiment["Samples"]]
                improvement_curve = experiment["Current_best_curve"]  # a list of dicts
                improvement_curve = [i[self.objective.name] for i in improvement_curve]
                if self.recommendation_granularity_value == 1:
                    improvement_start_index = current_iteration-1
                    improvement_end_index = current_iteration
                    multi_model = False
                elif self.recommendation_granularity_value == np.inf:
                    improvement_start_index = 0
                    improvement_end_index = len(improvement_curve) - 1
                    time_start_index = 0
                    time_end_index = len(improvement_curve) - 1
                metric = self.performance_metric.compute(improvement_curve,
                                                         prediction_infos,
                                                         improvement_start_index,
                                                         improvement_end_index,
                                                         multi_model)
                experiments_with_model_metrics.append({"Experiment": experiment,
                                                       "metric": metric,
                                                       "avg_time":
                                                       self.__get_average_time_to_build_models(metric["Model_combination"],
                                                                                               prediction_infos,
                                                                                               time_start_index,
                                                                                               int(time_end_index))})
            sorted_experiments_by_metric = \
                sorted(filter(lambda experiment_with_metric:
                              experiment_with_metric["metric"]["average_relative_improvement"] is not None,
                              experiments_with_model_metrics),
                       key=lambda experiment: experiment["metric"]["average_relative_improvement"],
                       reverse=True)
            filtered_experiments_by_time = (
                list(filter(lambda experiment: (experiment["avg_time"] is not None), sorted_experiments_by_metric)))

            i = 0
            resulting_best_combination = None
            while i < len(filtered_experiments_by_time):
                if self.threshold_type == "Soft":
                    # If improvement is still good (better than average) - check time thresholds.
                    # If improvement is bad, rather take the most performant one
                    avg_imp = sum([experiment["metric"]["average_relative_improvement"]
                                   for experiment in filtered_experiments_by_time])/len(filtered_experiments_by_time)
                    if filtered_experiments_by_time[i]["metric"]["average_relative_improvement"] >= avg_imp and \
                            filtered_experiments_by_time[i]["metric"]["average_relative_improvement"] > 0:
                        threshold_flag = True
                        if filtered_experiments_by_time[i]["avg_time"] >= self.time_to_build_model_threshold:
                            threshold_flag = False
                        if threshold_flag is True:
                            self.logger.info(
                                f"Recommended combination of models with performance \
                                    {filtered_experiments_by_time[i]['metric']['average_relative_improvement']} is: \
                                    {filtered_experiments_by_time[i]['metric']['Model_combination']}")
                            resulting_best_combination = filtered_experiments_by_time[i]["metric"]["Model_combination"]
                            break
                        else:
                            self.logger.info(
                                f"Combination {filtered_experiments_by_time[i]['metric']['Model_combination']} has a good performance \
                                    ({filtered_experiments_by_time[i]['metric']['average_relative_improvement']}), but violates the time threshold \
                                        {self.time_to_build_model_threshold} seconds")
                            i += 1
                    else:
                        resulting_best_combination = filtered_experiments_by_time[0]["metric"]["Model_combination"]
                        break
                else:
                    # hard threshold type (a model with a violated threshold is never recommended)
                    threshold_flag = True
                    if filtered_experiments_by_time[i]["avg_time"] >= self.time_to_build_model_threshold:
                        threshold_flag = False
                    if threshold_flag is True:
                        self.logger.info(
                            f"Recommended combination of models with performance \
                                {filtered_experiments_by_time[i]['metric']['average_relative_improvement']} is: \
                                {filtered_experiments_by_time[i]['metric']['Model_combination']}")
                        resulting_best_combination = filtered_experiments_by_time[i]["metric"]["Model_combination"]
                        break
                    else:
                        self.logger.info(
                            f"Combination {filtered_experiments_by_time[i]['metric']['Model_combination']} has a good performance \
                                ({filtered_experiments_by_time[i]['metric']['average_relative_improvement']}), but violates the time threshold \
                                    {self.time_to_build_model_threshold} seconds")
                        i += 1
            if resulting_best_combination is None and self.threshold_type == "Soft" and len(filtered_experiments_by_time) > 0:
                # every source with a good improvement builds its models too slowly: rather take the most performant one
                resulting_best_combination = filtered_experiments_by_time[0]["metric"]["Model_combination"]
            if resulting_best_combination is None:
                return None
            else:
                search_space = load_search_space(self.database, self.experiment_id)
                return self._build_model_descriptions(resulting_best_combination, search_space)

    def _build_model_descriptions(self, model_combination: Dict, search_space: SearchSpace) -> Dict[str, Dict]:
        """
        Takes the description of every model of the current experiment from the recommended models' combination.
        The regions of one level share their model, so the description of the first region of a level is taken.
        :param model_combination: dict. Description of the recommended models' combination, keyed by region index
        :param search_space: search space of the current experiment
        :return: the descriptions to be used by the predictor, {model name: {"Surrogate": ..., "Optimizer": ...}}
        """
        predictor_block = self.experiment_description["ConfigurationSelection"]["Predictor"]
        model_names = [name for name in predictor_block if "Model" in name]

        new_descriptions = {}
        for region_index, model_description in model_combination.items():
            region = search_space.regions[int(region_index)]
            model_name = model_names[region[0].level]
            if model_name in new_descriptions:
                continue

            new_descriptions[model_name] = self._surrogate_and_optimizer(model_description["Model"])
        return new_descriptions

    @staticmethod
    def __get_average_time_to_build_models(model_combination: dict, prediction_infos: list,
                                           start_index: int, end_index: int):
        """
        Computes average time to build a single model within the combination
        :param model_combination: dict. Description of a used models' combination
        :param prediction_infos: list. Information about made prediction for each sample
        :param start_index: int. From which iteration the model should be evaluated
        :param end_index: int. To which iteration the model should be evaluated
        :return: average time to build model
        """
        if len(prediction_infos) <= end_index:
            end_index = len(prediction_infos) - 1
            if start_index >= end_index:
                return None
        if model_combination is None:
            return None

        # calculate average time
        times = [model["time_to_build"] for model in model_combination.values()]
        if len(times) > 0:
            return sum(times)/len(times)
        else:
            return None
