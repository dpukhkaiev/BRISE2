## Main node.
###### This folder contains main BRISE logic for parameter balancing.

#### Dependencies

- Python 3.12,
- Python external modules listed in [environment.yml](./environment.yml)


#### How to run

Entry point is the `main.py` module.

There is also a wrapper for the main.py, `api-supreme.py`, which is the default command of the main-node container.
It listens to RabbitMQ queues and lets a client (the front-end, the benchmark) control the BRISE launch and run: start, stop,
check status and download the Experiment dump. It also computes the plots that the front-end requests from main-node.

- Activate conda environment

`conda activate brise-270`

- Run BRISE with default configuration file ([experiment_description](Resources/EnergyExperiment/EnergyExperiment.json):

`python3.12 main.py`

- Run BRISE with specific Experiment Description file:

`python3.12 main.py ./relative/path/to/config/file.json`