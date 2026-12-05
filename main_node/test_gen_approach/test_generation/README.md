## wfl_parser_textx.py
```bash
python3 wfl_parser_textx.py grammar.tx base.wfl
# Output: output_textx.txt
```
**Dependencies:**
- textX

This Parser uses a defined grammar.tx (defines grammar used by feature models of Waflle) to parse .wfl files like base.wfl. The Class provides a parse_feature() method for parsing the features of the feature model and then return a List of feature dimensions used for pairwise sampling. parse_min_max() and parse_enums() both return a dictionary mapping min max values to specific features (also parsed from the feature model) and a dictionary mapping attribute names to a list of valid values.

---

## pairwise_generator.py
```bash
python3 pairwise_generator.py grammar.tx base.wfl
```
**Dependencies:**
- allpairspy

This script uses 2-wise sampling to generate configurations from the list of feature dimensions (output of of wfl_parser_textx.py). By this we get a set of configurations that contain every pair of feature choices at least once. Extracted feature dimensions are extended by an extra dimension of the 9 context variants (2-float-so, ...) which define the type of search space and number of objectives for the experiment. Each configuration is stored in a PairwiseConfig dataclass.

---

## selenium_validator.py

**Dependencies**
- selenium
- webdriver-manager

This script is an automated browser script that turns the output of **pairwise_generator.py** into real BRISE configurations by navigating through the Waffle UI. For each **PairwiseConfig** it opens a new chrome browser window and visit the Waffle UI (localhost:8000). It loads the appropriate feature model (2-float-so.wfl, ...) into the UI und then processes through the staged configuration step by step. At each step there are either from fields presented which are automatically filled with the dedicated values. Because **pairwise_generator.py** is not constraint aware, some generated configurations will be naturally invalid. These will be detected the Waffle. But because of this, the amount of invalid configs can be so high, that the output is too small and not suited for integration testing. To avoid too much invalidations, WFL_CONFLICTS have been defined to handle specific configurations.

For exmaple: A PairwiseConfig can contain multiple Algorithms for the Optimizer each having a own constraint and creating conflicts. There are some cases where no legal value for e.g. **PopulationSize** that satisfy the various Algorithm constraints. That's why the selenium validator handles this by not selecting specific features when other conflicting features have already been selected.

After completing all steps a configuration is either downloaded as a valid configurations and put into the **output_configs/** directory or the configuration is rejected because of a constraint validation error, which is then looged in **invalid_configs.log**. The browser is then closed and the next configurations goes throught the same process. At the end the **output_configs/** directory contains the .json files that passed Waffle's staged configurations, which can then be used as Experiments for BRISE.

Start a running instance of BRISE first, which also runs an instance of the Waffle UI to generate real BRISE configurations:
```bash
./brise.sh up -m docker-compose
```

Run all 100 configs:
```bash
python3 selenium_validator.py
```

Run first N configs:
```bash
python3 selenium_validator.py 25
```

Run a range (configs 25–49):
```bash
python3 selenium_validator.py 50 25
```

Run a single config (e.g. config 17):
```bash
python3 selenium_validator.py 18 17
```

---

## run_pipeline.py
`../run_pipeline.py` runs the whole pipeline in one command, with BRISE and Waffle already running: Phase 1 (the
pairwise generation and the Waffle validation above) and then Phase 2 (the integration tests of `../integration_tests/`
on every configuration of **output_configs/**).

```bash
python3 ../run_pipeline.py                                              # both phases
python3 ../run_pipeline.py --phase1-only                                # generation and validation only
python3 ../run_pipeline.py --phase2-only                                # integration tests only
python3 ../run_pipeline.py --configs 3 8 15                             # Phase 1 for these pairwise configs
python3 ../run_pipeline.py --phase2-only --test-module test_config_selection_loop
```

`--test-configs` restricts Phase 2 to the named files of **output_configs/**, and `--pytest-args` passes further arguments
to pytest.

---

## quant_metrics.py
This script provides quantitative metrics for this Phase to measure how well BRISE's feature model is covered. These quantitative metrics serve the purpose of assessing the effectivness of this approach.

The metrics are:

### Group 1 Basic feature metrics:
- **feature dimensions: 67** -> the number of decision points the generator samples: the parser's features and the enum attributes, minus the blacklist
- **total feature values including .None features: 152** -> the number of selectable features across all feature dimensions (.None features represents a feature not being selected in an optional or xor feature group)
- total feature values excluding .None features: 108

### Group 2 Pairwise Generation:
- **Test Suite Size (TSS)/Configurations: 100** -> number of configurations generated by pairwise sampling
- **Feature coverage of pairwise sampling (including and exlcuding .None): 100%** (as expected)

### Group 3 Configuration Space Reduction (CSR):
Calculates the reduction from the number all possible combinations to the number configurations generated by pairwise sampling.
- **exhaustive (number of possible combinations): about 2.99 x 10^23**
- **CSR ratio: 3.35 x 10^-22** -> means that the reduction to 100 generated configs in pairwise_generator.py is nearly 100%
Telling us that pairwise sampling is strongly efficient sampling strategy for BRISE's feature model

### Group 4 Feature coverage and Invalid Configuration Ratio (ICR):
- **Valid configurations: 100 of 100 total** -> number of configs which are valid and contain no constraint validation (produced by Waffle). 
- **ICR: 0%**
- **feature coverage excluding .None: 91.7% (110 of 120)** -> the valid configurations hold 91.7% of all options, an enum attribute counted by place
- **uncovered features: 10** -> a list of features that do not appear in any valid configurations excluding .None
### Group 5 Jaccard distance
Jaccard distance tells us how similar all 100 valid configurations are, by the options each holds. A distance of 0 would mean that two configs hold exactly the same options while a distance of 1 means that two sets of options share no similarity. Too much similarity would mean that the test suite is pretty redundant.

- **average distance: 0.46** means that the average pair of configs differ in about 46% of their options
- **min distance: 0.00** means at least one pair of configs holds the same options (they differ in parameter values only)
- **max distance: 0.93** means the most differing pair share only about 7% of their options

### Group 6 Tuple Occurence
This metrics check wether the 100 valid configs together cover all feasible option pairs.
- **total pairs: 7025** (12 infeasible pairs excluded)
- **covered pairs: 54.1%** meaning that about 46% of option pairs do not appear, likely because of the constraints of the feature model and of pairs that need a context the products don't have

### Group 7 Redundant configurations (RC)
If an option pair has already appeared in one valid configuration, any further configurations containing the same pair is redundant from pairwise coverage.

- **excess redundant ocurrences (RC): 38473**
- **redundancy ratio (RR): 5.48** -> on average, each pair appears about 5.48 more often as necessary
- **effeciency score: 0.09** -> only 9% of tuple-testing effort was productive. The other 91% are retested pairs that had already been seen, which is probably a consequence of of structural similarity

A score of 1.0 would mean, that every pair is only covered by one configurations and appears in no other configuration again.

```bash
python3 quant_metrics.py
```

### Summary Table

| Metric | Abbrev | Value |
|---|---|---|
| Feature dimensions (parsed from WFL) | — | 67 |
| Total feature values (incl. .None) | — | 152 |
| Total feature values (excl. .None) | — | 108 |
| Pairwise configs generated | TSS | 100 |
| Feature coverage by pairwise (incl. .None) | FC | 100% |
| Feature coverage by pairwise (excl. .None) | FC | 100% |
| Exhaustive theoretical space | — | 2.99 * 10²³ |
| Configuration space reduction ratio | CSR | 3.35 * 10⁻²² |
| Valid configs (pass Waffle) | VCR | 100 / 100 (100%) |
| Invalid config ratio | ICR | 0% |
| Options of the valid configs (excl. .None, enum attributes by place) | — | 120 |
| Feature coverage of valid configs (excl. .None) | FC | 91.7% |
| Uncovered features (excl. .None) | — | 10 |
| Jaccard avg diversity | CD | 0.46 |
| Jaccard min diversity | CD | 0.00 |
| Jaccard max diversity | CD | 0.93 |
| Feasible pairwise pairs (excl. infeasible/WFL_CONFLICTS) | — | 7025 |
| Covered pairs | TO | 54.1% |
| Excess tuple occurrences | RC | 38473 |
| Redundancy ratio | RR | 5.48 |
| Efficiency score | — | 0.09 |
