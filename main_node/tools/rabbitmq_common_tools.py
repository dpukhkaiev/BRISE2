import logging
import os
import pika
import threading
from typing import Callable, List


class RabbitMQConnection(threading.Thread):
    """
    The class contains commonly used tools to communicate with Event Service
    """
    def __init__(self, module, experiment_id: str):
        """
        :param module: the component the listener belongs to
        :param experiment_id: the experiment of the component; a crash of the listener is reported to it
        """
        super(RabbitMQConnection, self).__init__()
        self.module = module
        self.experiment_id = experiment_id
        self.logger = logging.getLogger(str(module))
        self.bind_flag = False
        self.host = os.getenv("BRISE_EVENT_SERVICE_HOST")
        self.port = int(os.getenv("BRISE_EVENT_SERVICE_AMQP_PORT"))
        self.conn_params = pika.ConnectionParameters(self.host, self.port)
        self.connection = pika.BlockingConnection(self.conn_params)
        self.channel = self.connection.channel()
        self._is_interrupted = False
        self.bind_and_consume()

    def bind_and_consume(self):
        """
        The function to define queues to listen for
        """
        pass

    def stop(self, ch=None, method=None, properties=None, body=None):
        """
        The function for thread stop
        """
        self._is_interrupted = True

    def run(self):
        """
        Point of entry to tasks results consumers functionality,
        listening of queue with task result.
        A callback that raises is reported to the experiment, and the listener ends with its exception.
        """
        try:
            run_and_report_crash(self.experiment_id, self._consume)
        finally:
            self.logger.info(f"{self.module} is shutting down.")
            if self.connection.is_open:
                self.connection.close()

    def _consume(self):
        while not self._is_interrupted:
            self.channel.connection.process_data_events(time_limit=1)  # 1 second


def run_and_report_crash(experiment_id: str, target: Callable, *args) -> None:
    """
    Runs the target with the arguments. If it raises, the crash is published to the experiment's
    `experiment_crash_exchange` as `<thread>: <type>: <message>`, and the exception propagates.
    A failure to publish the crash is logged, and the exception of the target still propagates.
    :param experiment_id: the experiment whose component runs the target
    :param target: the function a thread of the component runs
    """
    try:
        target(*args)
    except Exception as error:
        report = f"{threading.current_thread().name}: {type(error).__name__}: {error}"
        try:
            publish(exchange='experiment_crash_exchange', routing_key=experiment_id, body=report)
        except Exception:
            logging.getLogger(__name__).exception(f"The crash was not reported to the experiment {experiment_id}: {report}")
        raise


def publish(exchange: str, routing_key: str, body):
    """
    The function to publish the message to Event Service
    :param exchange: target exchange
    :param routing_key: defines experiment ID of this message
    :param body: the body of the message
    """
    host = os.getenv("BRISE_EVENT_SERVICE_HOST")
    port = int(os.getenv("BRISE_EVENT_SERVICE_AMQP_PORT"))
    conn_params = pika.ConnectionParameters(host, port)
    channel = pika.BlockingConnection(conn_params).channel()
    try:
        channel.basic_publish(exchange=exchange, routing_key=routing_key, body=body)
    except pika.exceptions.ChannelWrongStateError as err:
        if not channel.is_open:
            logging.getLogger(exchange).warning("Attempt to send a message after closing the connection")
        else:
            raise err


def delete_queues(queues: List[str]):
    """
    Delete queues of Event Service
    :param queues: the names of the queues to delete
    """
    host = os.getenv("BRISE_EVENT_SERVICE_HOST")
    port = int(os.getenv("BRISE_EVENT_SERVICE_AMQP_PORT"))
    connection = pika.BlockingConnection(pika.ConnectionParameters(host, port))
    try:
        channel = connection.channel()
        for queue in queues:
            channel.queue_delete(queue=queue)
    finally:
        connection.close()
