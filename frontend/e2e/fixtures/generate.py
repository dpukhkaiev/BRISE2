"""
Generates the events of one scenario for the browser tests (e2e/): what main-node sends the dashboard.
  - the description event, as main.py sends it: the experiment's id (a seeded random uuid, as the experiment's
    unique_id is a random uuid), the experiment description without Context.SearchSpace, and the regions of the
    search space (SearchSpace.describe_regions());
  - the crash event, as main.py sends it when the experiment crashes: the experiment's id and the reason of the crash
    (APIMessageBuilder's CRASH message, with a fixed reason);
  - N "new" events, as Experiment.add_configuration sends them: a list of one {"parameters", "results"}, the
    configuration sampled by main-node's own SearchSpace and kept in measured form (its active parameters only). Each
    configuration is sent once, as main-node sends it once it is measured: a sample sent already is drawn again.
The results are random (seeded), where main-node sends the average of the configuration's tasks: no check of the
browser tests reads a result's value.

Regenerate, never edit by hand, when main-node's message formats or the scenario change. Run from main_node/ in the
brise-270 environment:
    python ../frontend/e2e/fixtures/generate.py Resources/HyperHeuristic/hh_experiment.json 30 ../frontend/e2e/fixtures/hh_experiment.json
"""
import json
import random
import sys
import uuid

import pandas as pd

sys.path.insert(0, ".")
from tools.initial_config import load_experiment_setup  # noqa: E402
from tools.front_API import APIMessageBuilder  # noqa: E402
from configuration_selection.sampling.mersenne_twister import MersenneTwister  # noqa: E402

path, n, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
random.seed(1)
description, search_space = load_experiment_setup(path)
objectives = description["Context"]["TaskConfiguration"]["Objectives"]
samplers = [MersenneTwister({}, region) for region in search_space.regions]

if n > search_space.size:
    sys.exit(f"N={n} is more than the {search_space.size} configurations of the search space")

new_events = []
sent = set()
while len(new_events) < n:
    full = pd.concat([sampler.sample() for sampler in samplers], axis=1).iloc[0].to_dict()
    parameters = search_space.keep_active_parameters(full)
    parameters = {name: (value.item() if hasattr(value, "item") else value) for name, value in parameters.items()}
    key = json.dumps(parameters, sort_keys=True)
    if key in sent:
        continue
    sent.add(key)
    results = {name: random.uniform(0, 100) for name in objectives}
    new_events.append([{"parameters": parameters, "results": results}])

experiment_id = str(uuid.UUID(int=random.getrandbits(128), version=4))  # drawn last, so the events above do not change
experiment_description = json.loads(json.dumps(description))
del experiment_description["Context"]["SearchSpace"]
regions = search_space.describe_regions()
crash_event = APIMessageBuilder.build("CRASH", experiment_id=experiment_id, reason="ComponentCrash: repeater: ValueError: no tasks")
with open(out, "w") as f:
    json.dump({"source": path,
               "description_event": {"experiment_id": experiment_id, "experiment_description": experiment_description, "regions": regions},
               "crash_event": crash_event,
               "new_events": new_events}, f, indent=1)

# a region is drawn from the configurations that have a parameter of it (a hierarchical region's parameters are active
# together, a flat region's may be inactive one by one): print the count per region
for region in regions:
    names = [parameter["Name"] for parameter in region["Parameters"]]
    count = sum(any(name in event[0]["parameters"] for name in names) for event in new_events)
    print(f'{region["ActivationCategory"]}: {count} of {n} configurations')
print(out, "regions:", len(regions), "events:", n)
