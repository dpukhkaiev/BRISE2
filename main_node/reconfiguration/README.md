# Dynamic Reconfiguration Mechanism

The Dynamic Reconfiguration Mechanism changes the product configuration of a running experiment: it switches a
variability point to another variant (`change_variant`) or changes the attributes of a selected feature
(`change_attributes`). The experiment goes on with the changed components; nothing is restarted.

[reconfiguration_module.py](reconfiguration_module.py) is built for every experiment. It receives the requests, checks
them and keeps them pending until they are applied. [reconfiguration_executor.py](reconfiguration_executor.py) and
[effector.py](effector.py) apply them.

## Requests

A request names a variability point (a key of the product configuration, for example `CandidateSelector`) and its new
description. Requests come in batches, and a batch is accepted or rejected as a whole:
- a component of main-node makes a batch with `with reconfiguration_module.batch():` (transfer learning does so for a
  recommended model);
- a client sends one message to the experiment's queue: the exchange `reconfiguration_exchange`, with the experiment's id
  (`experiment_id` of the `experiment/description` event) as the routing key. One message is one batch, a single event or a
  list of events:

```json
[
  {"type": "variant", "data": {"vp": "CandidateSelector", "parent_nodes": ["Model"],
                               "new_feature": {"RandomMultiPointProposal": {"NumberOfPoints": 1, "Type": "random_multi_point"}}}},
  {"type": "attributes", "data": {"vp": "Predictor", "new_attributes": {"WindowSize": 0.5}}}
]
```

`parent_nodes` is optional and narrows a variant change to a subtree, for example one model
of several. A batch is rejected when an event lacks a key, names a variability point that the product configuration does not
have, or one that no component can change. If the message has a `reply_to`, it is answered under its `correlation_id` with
`{"status": "accepted"}` or `{"status": "rejected", "msg": <the reason>}`.

## Applying reconfiguration

An accepted batch stays pending. `ConfigurationSelection` applies the pending requests on its own thread, before it predicts the
next configurations, so a model is never changed while it predicts. Each request is applied once, in the order requested; a later
request for the same variability point and parent nodes replaces a pending one.

Every apply is reported as a `reconfiguration` event, `applied` or `failed`, with the ids of the batches it took (the
`correlation_id`s of the messages) and the changed variability points. A failed apply also carries the error and raises.

The components, that can be changed, register an effector: a method marked with `@Effector.effector(<variability point>)`:
`Predictor` (and its attributes), `SamplingStrategy`, the models with their `Surrogate`, `Optimizer`, `Validator` and
`CandidateSelector`, `TransferLearning`, `RepetitionManager` and `StopCondition`. A new variability point becomes changeable
once its component registers an effector.

A `StopCondition` change replaces the experiment's stop conditions. A time limit still counts from the start of the experiment,
so a lowered limit that has already passed ends the experiment at the next check.

## The behaviour mock

[reconfiguration_behaviour_mock.py](reconfiguration_behaviour_mock.py) makes requests from a `Reconfiguration` block of the
product configuration, to benchmark and test the mechanism without a client. The feature model does not offer the block; the
benchmark runner ([`benchmark/benchmark_runner.py`](../../benchmark/benchmark_runner.py), the `dynamic_reconf_*` scenarios) adds
it to the descriptions it starts. Without the block the mock does nothing.

```json
"Reconfiguration": {
  "AfterXConfigurations": {"amount": 5, "performAmount": 1, "vp": "CandidateSelector",
                           "description": {"RandomMultiPointProposal": {"NumberOfPoints": 1, "Type": "random_multi_point"}}}
}
```

Each key is a trigger: `AfterDefault` (the first configuration after the default one), `NewConfiguration` (every
configuration), `AfterXConfigurations` (every `amount`-th configuration) or `TimeLeft` (once, when a time-based stop
condition has less than `time` seconds left). A trigger type used twice gets a suffix, `AfterXConfigurations_0`. Its action
has either `vp` (a variant change, optional `identifiers` as the parent nodes) or `attributes` (an attribute change), and the
`description`; `performAmount` limits how often it runs. A block with an unknown trigger, or an action with neither `vp` nor
`attributes`, is refused when the experiment starts.

The results CSV of every experiment has two columns: `reconfiguration_actions`, the actions the mock performed, and
`reconfigurations`, the applies of the module.

## Known gaps

- The current product configuration is saved nowhere: the database and the dashboard keep the configuration the experiment
  started with. The dashboard reads no `reconfiguration` event yet.
- An optional feature can be neither activated nor deactivated directly. A request replaces the description of a variability
  point that the product configuration has; a feature that was not selected at the start cannot be requested.
- A request is not checked against the feature model: a change can select a combination, or attribute values, that Waffle
  would refuse.
