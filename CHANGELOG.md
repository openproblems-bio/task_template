# task_template 2.0.1

Brings the file formats in line with the common datasets of `openproblems-bio/datasets` v0.2.1. See [MIGRATION.md](MIGRATION.md) for what to change in a task repository.

## MINOR CHANGES

* `src/api/file_common_dataset.yaml` and `file_solution.yaml`: follow the format of the common datasets of `openproblems-bio/datasets` v0.2.1, in which `dataset_url` and `dataset_organism` are required and `dataset_reference` holds DOIs or BibTeX entries (PR #35).

## DOCUMENTATION

* `MIGRATION.md`: added the step to bring `src/api/file_common_dataset.yaml` in line with the format of the common datasets, which the steps of 2.0.0 left out (PR #35).

* `MIGRATION.md`: added the section from 2.0.0 to 2.0.1 (PR #36).

# task_template 2.0.0

Moves a task from S3 and h5ad files to LaminDB and AnnData zarr stores. See [MIGRATION.md](MIGRATION.md) for what to change in a task repository.

## BREAKING CHANGES

* All datasets, solutions and predictions are AnnData zarr stores (`*.anndata.zarr`) instead of h5ad files, and metrics write their scores to a json file (PR #24).

* The test resources are stored in LaminDB (`openproblems-bio/openproblems-staging`) instead of S3, and are created by `scripts/create_test_resources/cxg_mouse_pancreas_atlas.py` (PR #24).

* `run_benchmark`: write the results to one `--output_results` directory instead of five separate yaml outputs (PR #24).

* `run_benchmark`: `--component_uids` takes the uids directly, as `<namespace>/<name>:<uid>`, instead of a yaml file (PR #25).

* Replaced `scripts/create_resources/resources.sh` and the Seqera Cloud launch scripts with uv scripts that run on de.NBI and publish to LaminDB (PR #25).

* The test resources come from the production instance `openproblems-bio/openproblems` instead of `openproblems-bio/openproblems-staging`, where `openproblems-bio/datasets` v0.2.0 rebuilt them with new uids (PR #29).

* The scripts in `scripts/create_resources`, `scripts/create_test_resources` and `scripts/run_benchmark/run_full_denbi.py` only declare what is specific to the task: their logic and the versions of their dependencies come from the `common` submodule, which they depend on by path as `openproblems-common` (PR #29).

* Removed `scripts/run_benchmark/run_full_local.sh`, which read the datasets from `state.yaml` files that nothing makes anymore (PR #29).

* `run_benchmark`: the id of a run is the chain of steps that led to it (`<dataset_id>/<method_id>/<paramset_name>/<metric_id>`), and scores are tagged with `run_ids`, `metric_component` and `metric_run_id` (PR #24).

## NEW FUNCTIONALITY

* `run_benchmark`: added `--store_steps` to also publish the outputs of the methods and/or metrics, which are otherwise left in the work directory (PR #24).

* `run_benchmark`: the results contain a `runs.yaml` with every run of a method or metric that was attempted: what it is, whether it succeeded, the resources it used, for a metric its scores, and where its output is stored (PR #24).

* `run_benchmark`: if the Nextflow trace is enabled, each run in `runs.yaml` also records its exit code, its work directory, earlier attempts, and for a failed run the last lines of its stderr (PR #24).

* `run_benchmark`: each run in `runs.yaml` records the version of what it used: the `lamin://` uris of the dataset, and the uid of the LaminDB transform of the component, passed with `--component_uids` (PR #24).

* Added `scripts/create_resources/process_datasets.py` and `collect_datasets.py`, which make the task datasets from the common datasets in LaminDB under `task_template/datasets/<version>/` and group them in a collection (PR #25).

* Added `scripts/run_benchmark/run_full_denbi.py`, which registers the components in LaminDB and runs the benchmark on a collection of datasets; anything but staging needs a release (PR #25).

* `run_benchmark`: publish a `report/` next to the results, made with `reporting/process_task_results`, to review the quality control of a run; if making it fails, the results are published all the same (PR #24).

* `process_datasets.py`, `collect_datasets.py` and `run_full_denbi.py`: added `--test`, which runs the same steps on the test resources and publishes to `task_template/datasets/test/`, to rehearse a full run on the staging instance (PR #29).

* `scripts/create_test_resources/cxg_mouse_pancreas_atlas.py`: added `--local`, which puts the test resources in `resources_test/` without writing to LaminDB, and `--instance` (PR #29).

* Added `info.task_template_version` to `_viash.yaml`: the version of the template a task repository follows (PR #29).

* Added `MIGRATION.md`, which lists what to change in a task repository to follow a newer version of the template, starting with the move from version 1 to 2.0.0 (PR #29).

## MINOR CHANGES

* `process_datasets.py`: the common datasets are looked up under the `datasets/scrnaseq/` prefix that `openproblems-bio/datasets` v0.2.0 publishes to production, instead of `scrnaseq/` (PR #29).

* `scripts/create_test_resources/cxg_mouse_pancreas_atlas.py`: takes the common test dataset from the version in `info.test_resources` of `_viash.yaml` instead of a hardcoded uid (PR #29).

* Updated the `common` submodule: launching on the production instance always needs a release, also when it is the default instance of the repository (openproblems-bio/common_resources#50) (PR #29).

* Build workflow: updated `viash-io/viash-actions` to v7 (PR #29).

* `run_benchmark`: publish `report/` as one directory, so that it is registered in LaminDB as one artifact instead of one per file (PR #32).

* Updated the `common` submodule: a branch that moved or a second release gets its own pipeline transform, instead of being tracked as the commit before (openproblems-bio/common_resources#51) (PR #33).

* The components of `openproblems-bio/openproblems` come from its release `v2.2.0`, the first that reads AnnData zarr stores and `runs.yaml` (PR #31, PR #34).

## BUGFIXES

* Runs on de.NBI are tracked again: launched by commit, nf-lamin could not register the run, and its outputs ended up in the storage of the instance without being registered. The launch scripts now make the transform of the workflow themselves and pass it to nf-lamin (openproblems-bio/common_resources#50) (PR #29).

* `scripts/sync_resources.sh`: download the `lamin://` test resources, by updating the `common` submodule to openproblems-bio/common_resources#49 (PR #28).

* `scripts/run_benchmark/run_test_local.sh` and `src/workflows/process_datasets/test.sh`: use the v1 config parser of Nextflow, since the strict parser, the default in recent Nextflow versions, rejects the config Viash generates (viash-io/viash#806), and no longer pin Nextflow 24.04.3, which does not run on Java 25 (PR #27).

* Scripts run with `uv`: require Python `<3.15`, since `h5py` has no wheels for 3.15 yet (PR #27).

* `control_methods/true_labels` and `control_methods/random_labels`: read only `obs` and `uns` of their inputs with `ad.io.read_elem()` instead of the whole files, so they no longer run out of memory on a large dataset (PR #33).

# task_template 1.0.0

The template before it was versioned: every change up to PR #23. It has no tag.

## BREAKING CHANGES

* `run_benchmark`: replaced `--method_ids` with `--methods_include`/`--methods_exclude` and added `--metrics_include`/`--metrics_exclude` (PR #20).

## NEW FUNCTIONALITY

* Added `control_methods/true_labels` component (PR #5).

* Added `methods/logistic_regression` component (PR #5).

* Added `metrics/accuracy` component (PR #5).

* Added `control_methods/random_labels` component (PR #22).

* `run_benchmark`: run parameterised methods once per named paramset from `info.variants` or the new `--paramsets` file, tag scores with `paramset_name`/`paramset`, and allow `--methods_include`/`--methods_exclude` to target `<method_id>.<paramset_name>`, using the new paramset helpers in `common/nextflow_helpers/helper.nf` (PR #23).

* `methods/logistic_regression`: added an `--inverse_regularization_strength` argument with three `info.variants` as an example of a parameterised method (PR #23).

## MAJOR CHANGES

* Updated `api` files (PR #5).

* Updated configs, components and CI to the latest Viash version (PR #8).

* Updated to Viash 0.9.4 (PR #12).

* Use dependencies in `openproblems-bio/openproblems` (PR #12).

## MINOR CHANGES

* Updated `README.md` (PR #5).

* `run_benchmark`: write the commit the workflow ran from and the launch time into `task_info.yaml`, instead of publishing `_viash.yaml` verbatim (PR #18).

* Updated to Viash 0.9.7 (PR #19).

* Updated the `common` submodule (PR #19).

* Fixed broken documentation links in `README.md` and `CONTRIBUTING.md`, and added a quickstart to the README (PR #21).

* `run_test_local.sh` now runs as-is on the template's test resources (PR #21).

* Added a placeholder `thumbnail.svg` and scoped the common test resources to `cxg_mouse_pancreas_atlas` (PR #21).

## BUGFIXES

* `process_dataset`: also seed `np.random` when `--seed` is set (PR #22).

* `accuracy`: write `metric_values` as a list to match `metric_ids` (PR #22).
