### Events service based on RabbitMQ 

###### This folder contains configuration files for [RabbitMQ service](https://www.rabbitmq.com/)


#### Dependencies
Software requirements:
- Docker

### Structure
`./bin` contains two configuration files:
- `./bin/definitions.json` is used for describing all RabbitMq components (e.g. queues, exchanges, bindings, etc.). They will exist immediately after starting RabbitMq.
- `./bin/rabbitmq.conf` is used to configure ports and host name for RabbitMQ server.

## Customized components
There is a list of customized components that are described in `./bin/definitions.json`

The queues of an experiment are not in `./bin/definitions.json`: the **main-node** declares one queue per exchange below
(`<exchange><experiment id>`, bound with the experiment's id) when the experiment starts, and deletes them when it ends. `experiment_termination_exchange` is the exception: the main-node declares no queue for it, as each component binds a
queue of its own to it, which is deleted with the component's connection.

Queues:
- `task_result_exchange`: the queue with task results; connected **workers** and **WS_Client** on the **main-node**.
 Main communication steps relevant to this queue:
    1. A **worker** *enqueues* the results of each finished task into this queue. 
    2. The **WS_Client**  *dequeues* the results as soon as they are available.
    3. The **WS_Client** *collects* all results for specific configuration
    4. The **WS_Client** *enqueues* results of each configuration into the `measurement_results_exchange` queue. 
- `task_queue`: the queue with tasks; connected **workers** and **WS_Client** on the **main-node**.
Main communication steps relevant to this queue:
    1. The **WS_Client** *enqueues* as many tasks as repeater decided into this queue. 
    2. A **worker** *dequeues* a task as soon as the task is available and the worker is free
    3. A **worker**  gets a result for the task and *enqueues* the result into the `task_result_exchange` queue. 
    4. A **worker** sends an acknowledgment to the RabbitMQ server that task was correctly processed
- `default_configuration_results_exchange`: the queue with the result for **default configuration**; connected **repeater** and the **main** script in the **main-node**.
Main communication steps relevant to this queue:
    1. The **repeater** *enqueues* the result for default configuration into this queue in a case when the **repeater** has enough information about the **default configuration**
    2. The **main** script in the **main-node** *dequeues* the result for **default configuration** as soon as it is available
    3. The **main** script does initialize internal parameters and asks **WS_Client** to measure *N* new configurations, where N is number of **workers**
- `configurations_results_exchange`: the queue with the results for all configurations **except default** (default point have to be processed in a different way); connected **repeater** and the **main** script in the **main-node**.
Main communication steps relevant to this queue:
    1. The **repeater** *enqueues* the result for a configuration into this queue in a case when the **repeater** has enough information about the configuration
    2. The **main** script in the **main-node** *dequeues* the result for a configuration as soon as it is available
    3. The **main** checks **stop conditions** 
    4. In a case when **stop conditions** suggest to continue running BRISE, the **main** script sends new configuration for measuring
- `check_stop_condition_expression_exchange`: the queue with Stop Condition decision results; connected **stop conditions** and **stop condition validator**.
 Main communication steps relevant to this queue:
    1. A **stop condition** *enqueues* the own decision whether to stop or not current experiment.
    2. The **stop condition validator**  *dequeues* the **stop condition** decision as soon as it is available.
    3. The **stop condition validator** *collects* all decisions from all **stop conditions**
    4. The **stop condition validator** *enqueues* empty message to `stop_experiment_exchange` queue if the validation according to expression is passed. 
- `stop_experiment_exchange`: the queue with Stop Condition Validator decision about stopping experiment; connected **stop condition validator** and **main-node**.
 Main communication steps relevant to this queue:
    1. A **stop condition validator** *enqueues* the final decision about experiment stopping.
    2. The **main-node**  *dequeues* the **stop condition validator** message as soon as it is available.
    3. The **main-node** *enqueues* empty message to components via `experiment_termination_exchange` which is used to stop components. 
- `experiment_crash_exchange`: the crash of a thread of an experiment's components; connected **every component thread** and **main-node**.
 Main communication steps relevant to this queue:
    1. A component's thread that raises *enqueues* its error (`<thread>: <type>: <message>`) and ends with the exception.
    2. The **main-node** *dequeues* it and ends the experiment without a final report.
    3. The **main-node** *enqueues* empty message to components via `experiment_termination_exchange` which is used to stop components.
    4. The **main-node** sends the crash (`experiment_id`, which is `null` if the experiment did not exist yet, and `reason`) to the clients via `event_crash_sender`; it is also sent for a crash of the main-node itself.
- `main_start_queue`, `main_status_queue`, `main_stop_queue`, `main_download_dump_queue`, `main_responses`: queues for RPC to the main node. Main communication steps relevant to this queues:
    1. A client sends a request with a unique tag_id, and endpoint to publish results (mostly it is `main responses` queue)
    2. EventAPI on the main node dequeues request messages from those queues and do relevant action
    3. The main node publishes results to specified queue (mostly to `main responses`)
- `front_log_queue`, `front_default_queue`, `front_new_queue`, `front_predictions_queue`, `front_final_queue`, `front_experiment_queue`, `front_crash_queue`, `benchmark_final_queue`, `benchmark_crash_queue`: queues for sending events from nodes to consumers (e.g. benchmark, front-end). Each client has to have his own *queues* and those queues have to be registered in the specific *exchanger*. To save space and don't store unused messages in this queue message has **time to live** parameter that equal to **a second**. That means that consumer has one second to read a message if consumers don't read, that means that there no consumers and **messages will be deleted**.
Main communication steps relevant to this queues:
    1. A node sends an event message to specific queues via the specific *exchanger*
    2. Consumers get information about an event from their own queues
Exchanges:
- `event_log_sender`, `event_default_sender`, `event_new_sender`, `event_prediction_sender`, `event_final_sender`, `event_experiment_sender`, `event_crash_sender`: exchangers used to publish event messages to registered clients
- `experiment_termination_exchange`: the exchanger used for sending stop messages to each BRISE module

### Managing

There are at least two opportunities for managing the RabbitMQ node. First of all, it is a [terminal tool](http://manpages.ubuntu.com/manpages/trusty/man1/rabbitmqctl.1.html), and also more useful **management portal** that is deployed in this node on the 49154 port. 

You are able to use default user for managing. Login - **guest**, password - **guest**. You can easily add a new user via a `./bin/definitions.json` file.
