import json
import logging
import os
import threading
import time

import pika
import pika.exceptions
from worker_tools.reflective_worker_method_import import (
    get_worker_methods_as_dict
)

logging.basicConfig()


class WorkerMainThread(threading.Thread):
    """
    This class runs main worker process in a separate thread,
    connected to the `task_queue` as a consumer and sends a result of task to `task_result_exchange`
    """
    def __init__(self, host, port):
        """
        :param host: ip address of rabbitmq service
        :param port: port of rabbitmq main-service
        """
        super(WorkerMainThread, self).__init__()
        self.connection = pika.BlockingConnection(pika.ConnectionParameters(host, port))

        self.channel = self.connection.channel()
        self.channel.basic_qos(prefetch_count=1)  # prefetch_count is a parameter that limited number of taken task
        self.channel.basic_consume(queue='task_queue',
                                   on_message_callback=self.run_task)
        # Generate object with available executable methods
        self.worker_methods = get_worker_methods_as_dict()
        self.logger = logging.getLogger(__name__)
        self.logger.setLevel(logging.INFO)

    def run_task(self, ch, method, properties, body):
        task: dict = json.loads(body)
        self.logger.info(f"Got task: {task['task_name']} ID: {task['task_id']}.")

        if 'task_name' not in task.keys():
            self.logger.error(f"No task name provided in {task}")
        else:
            if not task['task_name'] in self.worker_methods:
                # if worker don't have method
                self.logger.error(f'Task {task["task_name"]} is not supported. '
                                  f'Supported Tasks are: {list(self.worker_methods.keys())}.')
            else:
                # pointer to method execution
                w_method = self.worker_methods[task["task_name"]]

                # Execute task
                task_started_at = time.perf_counter()
                try:
                    result_from_worker = w_method(task)
                    if result_from_worker is None:
                        self.logger.warning(f"{w_method} did not return any results.")
                        result_from_worker = {}
                except Exception as e:
                    self.logger.error(f"Task execution failed with: {e}", exc_info=True)
                    result_from_worker = {}
                evaluation_time = (time.perf_counter() - task_started_at) * 1000
                # format a result according to result structure
                for key in task["result_structure"]:
                    if key not in result_from_worker:
                        result_from_worker[key] = None
                res = {
                    'id_measurement': task["id_measurement"],
                    'task_result': {
                        'task id': task["task_id"],
                        'worker': f"{os.uname()[1]}",
                        'evaluation_time': evaluation_time,
                        'result': result_from_worker
                    }
                }
                self.channel.basic_publish(exchange='task_result_exchange',
                                           routing_key=task["experiment_id"],
                                           body=json.dumps(res))
                ch.basic_ack(delivery_tag=method.delivery_tag)  # acknowledge that task was finished

    def run(self):
        try:
            self.channel.start_consuming()

        except pika.exceptions.AMQPError:
            pass  # in case of termination task

        except Exception as e:
            self.logger.error(f"Worker Thread was terminated by {e}.", exc_info=True)


# Basic functionality
while True:
    w_thread = WorkerMainThread(os.getenv("BRISE_EVENT_SERVICE_HOST"), os.getenv("BRISE_EVENT_SERVICE_AMQP_PORT"))
    w_thread.start()
    w_thread.join()  # the thread ends when its connection is lost: connect again
