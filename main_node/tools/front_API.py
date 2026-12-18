import inspect
from logging import getLogger

from tools.singleton import Singleton


class API(metaclass=Singleton):
    """
    The singleton - enabled decorator for the API object with exposed `send` method instead emit.
    """
    # These should be kept updated according to the APIMessageBuilder functionality!
    SUPPORTED_MESSAGES = {
        "LOG": ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        "DEFAULT": ["CONFIGURATION"],
        "NEW": ["CONFIGURATION", "TASK"],
        "PREDICTIONS": ["CONFIGURATIONS"],
        "FINAL": ["CONFIGURATION"],
        "EXPERIMENT": ["DESCRIPTION"],
        "CRASH": ["EXPERIMENT"],
        "RECONFIGURATION": ["APPLIED", "FAILED"]
    }

    def __init__(self, api_object=None):
        """
        Initializes API singleton (with or without provided API object to wrap).
        :param api_object: Object. Should support method "emit" with following signature:
                api_object.emit(message_type:str, message_subtype:str, message:str)
        """

        self.logger = getLogger(__name__)

        if not api_object:
            self.logger.warning("Running BRISE without the API!")

            class DummyAPI:
                """Stub for the api object"""

                def emit(self, *args, **kwargs):
                    return args, kwargs

            self._api_object = DummyAPI()
        else:
            object_methods = [method_name for method_name in dir(api_object)
                              if callable(getattr(api_object, method_name))]
            # check parameters of the API's emit() method (must be either correctly named or at least compatible by type)
            if "emit" in object_methods:
                emit_method_parameters = inspect.signature(api_object.__class__.emit).parameters
                if len(emit_method_parameters.keys()) > 3 \
                        and str(emit_method_parameters[list(emit_method_parameters.keys())[1]].annotation) == "<class 'str'>" \
                        and str(emit_method_parameters[list(emit_method_parameters.keys())[2]].annotation) == "<class 'str'>" \
                        and str(emit_method_parameters[list(emit_method_parameters.keys())[3]].annotation) == "<class 'str'>":

                    if 'message_type' not in emit_method_parameters.keys() \
                            or 'message_subtype' not in emit_method_parameters.keys() \
                            or 'message' not in emit_method_parameters.keys():
                        self.logger.warning("Parameter names of the emit() method are untypical for your API object."
                                            "It is advisable to check emit() parameters."
                                            "Expected parameters are: 'message_type', 'message_subtype', 'message'")

                    self._api_object = api_object
                else:
                    raise AttributeError("Provided API object has unsupported 'emit()' method."
                                         "Its parameters do not correspond to the required!"
                                         "Expected parameters are: 'message_type: str', 'message_subtype: str', 'message: str'")
            else:
                raise AttributeError("Provided API object doesn't contain 'emit()' method")

    def send(self, message_type: str, message_subtype: str, **key_value_params):
        """
        Actual wrapper for the "emit" method of the API object.
        :param message_type: String. One of the supported types: SUPPORTED_MESSAGES.keys()
        :param message_subtype: String. Subtype of message with respect to the message type: SUPPORTED_MESSAGES[TYPE]
        :param key_value_params: Parameters that will be passed to the message constructor in APIMessageBuilder class.
        :return: Result of API`s emit action.
        """

        try:
            assert type(message_type) is str, \
                "Wrong API message type object! Got: %s, should be string." % type(message_type)

            assert type(message_subtype) is str, \
                "Wrong API message subtype object! Got: %s, should be string." % type(message_subtype)

            assert message_type.upper() in API.SUPPORTED_MESSAGES.keys(), \
                "Message type is not supported! Got: %s, supported: %s" % \
                (message_type, str(list(API.SUPPORTED_MESSAGES.keys())))

            assert message_subtype.upper() in API.SUPPORTED_MESSAGES[message_type.upper()], \
                "Message subtype is not supported! Got %s, supported: %s" % \
                (message_subtype.upper(), str(API.SUPPORTED_MESSAGES[message_type.upper()]))

            # All is OK, sending the message.
            # --lowercase
            return self._api_object.emit(message_type.lower(),
                                         message_subtype.lower(),
                                         APIMessageBuilder.build(message_type.upper(), **key_value_params))

        except AssertionError as error:
            self.logger.error(error)


class APIMessageBuilder:
    """
    This enumeration class is responsible for the construction of payload of each message type.
    Each enumeration in these class in actual builder function.

    Currently supported message *types* are:
        LOG - payload is a string.
        NEW, DEFAULT, PREDICTIONS, FINAL - payload is a list of dictionaries with mandatory fields "
            parameters" and "results" and additional fields (for the extension).
        EXPERIMENT - payload is a dictionary.
        CRASH - payload is a dictionary.
        RECONFIGURATION - payload is a dictionary.

    Usage (used only in the API class):
    APIMessageBuilder.LOG(msg="log message")
    APIMessageBuilder.TASK(parameters=[{..}, .. {..}], results=[{..}, .. {..}], field=[[..], .. [..]])
    APIMessageBuilder.EXPERIMENT(experiment_description={..}, regions=[{..}, .. {..}])
    APIMessageBuilder.CRASH(experiment_id="..", reason="..")
    """

    @staticmethod
    def build(message_type: str, **kwargs):
        """
        Call the appropriate message constructor and return built message.
        :param message_type: String.
        :param kwargs: data to form a payload.
        :return: Message payload (string for LOG, list for TASK, dict for EXPERIMENT).
        """
        return {
            "LOG": APIMessageBuilder._build_log_message,
            "NEW": APIMessageBuilder._build_task_message,
            "PREDICTIONS": APIMessageBuilder._build_task_message,
            "DEFAULT": APIMessageBuilder._build_task_message,
            "FINAL": APIMessageBuilder._build_task_message,
            "EXPERIMENT": APIMessageBuilder._build_experiment_message,
            "CRASH": APIMessageBuilder._build_crash_message,
            "RECONFIGURATION": APIMessageBuilder._build_reconfiguration_message
        }[message_type.upper()](**kwargs)

    @staticmethod
    def _build_log_message(**kwargs) -> str:
        """
        Takes all values from key parameters and formats one message
        :param kwargs: parameters specified for formatting message. Usually should be {'msg': string_message}
        :return: String - message.
        """
        return "".join(str(x) for x in kwargs.values())

    @staticmethod
    def _build_task_message(**kwargs) -> list:
        """
        Builds list of dictionaries each representing the task (configuration, result and other metadata).

        :param kwargs: Should contain at least "parameters" and "results" key parameters, values - lists with one entry
            per configuration (for "parameters", the map of each active parameter to its value).

            Example of shape if only "parameters" and "results" have been provided (other key params also possible):
            {
                "parameters" : [{"Context.SearchSpace.frequency": 2900.0, "Context.SearchSpace.threads": 12}, {...}],
                "results" : [{"energy": 100}, {"energy": 500}]
            }

        :return: List of dictionaries with specified keys.
        """
        # Validation of input.
        try:
            # Verify that all mandatory fields provided.
            assert "parameters" in kwargs.keys() and isinstance(kwargs["parameters"], list), \
                "The parameters(key parameter) are not provided or have invalid format!"
            assert "results" in kwargs.keys() and isinstance(kwargs["results"], list), \
                "The results(key parameter) are not provided or have invalid format!"

            # Verify that length of all parameters are the same.
            assert all(len(kwargs[key]) == len(kwargs["parameters"]) for key in kwargs.keys()), \
                "Different sizes of provided parameters!\n%s" % str(kwargs)
        except AssertionError as error:
            getLogger(__name__).error(error)
            raise KeyError("Invalid parameters passed to send message via API: %s" % error)

        message = []

        for index in range(len(kwargs["parameters"])):
            one_task = {}
            for field in list(kwargs.keys()):
                one_task[field] = kwargs[field][index]
            message.append(one_task)

        return message

    @staticmethod
    def _build_experiment_message(**kwargs) -> dict:
        """
            Takes all key-value parameters
            and checks if "experiment_id", "experiment_description" and "regions" are presents.
            Currently, it just provides validation of input (needed fields are present).

        :param kwargs: "experiment_id" (the unique id of the experiment), "experiment_description" (without
            Context.SearchSpace) and "regions" (SearchSpace.describe_regions(): the regions of the search space with
            their parameters) as mandatory fields.
        :return: Dictionary.
        """
        # Validation
        try:
            assert "experiment_id" in kwargs.keys(), "The experiment id is not provided!"
            assert "experiment_description" in kwargs.keys(), "The experiment description is not provided!"
            assert "regions" in kwargs.keys(), "The search space regions are not provided!"
        except AssertionError as error:
            getLogger(__name__).error(error)
            raise KeyError("Invalid parameters passed to send message via API: %s" % error)

        return {
            "experiment_id": kwargs["experiment_id"],
            "experiment_description": kwargs["experiment_description"],
            "regions": kwargs["regions"]
        }

    @staticmethod
    def _build_crash_message(**kwargs) -> dict:
        """
            Takes all key-value parameters
            and checks if "experiment_id" and "reason" are presents.
            Currently, it just provides validation of input (needed fields are present).

        :param kwargs: "experiment_id" (the unique id of the experiment that crashed, None if it crashed before it
            existed) and "reason" (the type and the message of the exception that ended it) as mandatory fields.
        :return: Dictionary.
        """
        # Validation
        try:
            assert "experiment_id" in kwargs.keys(), "The experiment id is not provided!"
            assert "reason" in kwargs.keys(), "The reason of the crash is not provided!"
        except AssertionError as error:
            getLogger(__name__).error(error)
            raise KeyError("Invalid parameters passed to send message via API: %s" % error)

        return {"experiment_id": kwargs["experiment_id"], "reason": kwargs["reason"]}

    @staticmethod
    def _build_reconfiguration_message(**kwargs) -> dict:
        """
            Takes all key-value parameters
            and checks if "batch_ids" and "changes" are presents.
            Currently, it just provides validation of input (needed fields are present).

        :param kwargs: "batch_ids" (the ids of the request batches that the reconfiguration took) and "changes"
            (the changes it made, each with its variability point and identifiers) as mandatory fields, and "error"
            (the reason of a failure) for a reconfiguration that failed.
        :return: Dictionary.
        """
        # Validation
        try:
            assert "batch_ids" in kwargs.keys(), "The ids of the request batches are not provided!"
            assert "changes" in kwargs.keys(), "The changes of the reconfiguration are not provided!"
        except AssertionError as error:
            getLogger(__name__).error(error)
            raise KeyError("Invalid parameters passed to send message via API: %s" % error)

        message = {"batch_ids": kwargs["batch_ids"], "changes": kwargs["changes"]}
        if "error" in kwargs:
            message["error"] = kwargs["error"]
        return message
