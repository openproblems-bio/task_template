# Migrating a task repository to a newer version of the template

A task repository starts as a copy of this template and then lives on its own, so a change to the template does not reach it by itself. This file lists, per version of the template, what to change in a task repository to follow it.

## Versions

The template follows [semantic versioning](https://semver.org):

* **major**: a breaking change. A task repository needs manual work to follow it, described in a section below.
* **minor**: a change a task repository can take over without changing anything else.
* **patch**: a bug fix or a very small change, such as documentation.

A release of the template is the tag `vMAJOR.MINOR.PATCH`. A task repository records the version it follows in `_viash.yaml`:

```yaml
info:
  task_template_version: 2.0.1
```

A repository without this field follows version 1: datasets as h5ad files, test resources and results on S3.

To migrate, work through the sections between the version of the repository and the one you want, in order, and set `task_template_version` at the end of each.

## From 1 to 2.0.0

> [!NOTE]
> Every step below was run with the release candidates of the template itself: the rehearsal on the staging instance on 2026-12-15, and the release on production on 2026-12-16, on seven scRNA-seq datasets of up to 1.1 million cells.

Version 2 moves a task from S3 and h5ad files to [LaminDB](https://lamin.ai/openproblems-bio) and AnnData zarr stores, as [openproblems-bio/datasets](https://github.com/openproblems-bio/datasets) did for the common datasets.

| | Version 1 | Version 2 |
| --- | --- | --- |
| Datasets, solutions, predictions | `*.h5ad` | `*.anndata.zarr` |
| Scores | `score.h5ad` | `score.json` |
| Test resources | `s3://openproblems-data/resources_test/...` | `lamin://` artifacts and collections |
| Common datasets | `s3://openproblems-data/resources/datasets/...` | `datasets/<modality>/<id>/dataset.<format>.zarr` in LaminDB |
| Task datasets | `resources.sh`, `state.yaml` files on S3 | `process_datasets.py`, a collection in LaminDB |
| Full runs | Seqera Cloud on AWS, results on S3 | de.NBI through Seqera, results in LaminDB with nf-lamin |
| Scripts | shell scripts per task | uv scripts that declare the task, logic in `common` |

There are two instances. `openproblems-bio/openproblems-staging` is the default of every repository: it is for trying things out, and takes any branch. `openproblems-bio/openproblems` is production: it only takes a release, and only after the same steps ran on staging.

### Before you start

You need [uv](https://docs.astral.sh/uv/), Viash, Docker and Nextflow. To store test resources you need a Lamin account with write access to the staging instance (`lamin login`); without it, `--local` still lets you make them. To launch runs you need `tw`, logged in to the `openproblems-bio` Seqera workspace.

Keep a checkout of `task_template` at `v2.0.0` next to the repository: most steps copy a file from it and then put the task's own parts back.

### Steps

**Toolchain**

- [ ] Update the `common` submodule to the commit `task_template` v2.0.0 uses (`git -C ../task_template rev-parse v2.0.0:common`).
- [ ] `_viash.yaml`: set `viash_version: 0.9.7`.
- [ ] `.github/workflows/test.yaml`: use `edaro/viash-actions/.github/workflows/test.yaml@v7`. Earlier versions cannot download `lamin://` test resources.
- [ ] `.github/workflows/build.yaml`: use `viash-io/viash-actions/.github/workflows/build.yaml@v7`.
- [ ] Add `.lamin/current_instance` with `openproblems-bio/openproblems-staging`, without a newline at the end.

**`_viash.yaml`**

- [ ] `config_mods`: copy the line that sets the environment of the Docker engines (`ANNDATA_AUTO_SHARD_ZARR_V3=1` and the thread limits).
- [ ] `repositories`: take `openproblems-bio/openproblems` at `tag: v2.2.0` or later. Earlier releases cannot read zarr stores or `runs.yaml`, so `run_benchmark` fails with them.
- [ ] `info.test_resources`: leave for now, see "Test resources".

**File formats**

- [ ] `src/api/file_*.yaml`: `type: anndata_zarr` instead of `h5ad`, and `*.anndata.zarr` in the examples. The score file is `type: json`. Multimodal and spatial tasks use the format of their common datasets (`*.mudata.zarr`, `*.spatialdata.zarr`).
- [ ] `src/api/file_common_dataset.yaml`: follow the format of the common datasets, which changed with `openproblems-bio/datasets` v0.2.0. Take the definition of every slot the task reads from [`file_scrnaseq_dataset.yaml`](https://github.com/openproblems-bio/datasets/blob/main/src/api/file_scrnaseq_dataset.yaml) and the files it merges (`file_multimodal_dataset.yaml` and `file_spatial_dataset.yaml` for the other modalities). Do the same for the fields that other files of the task take over from it, such as the `dataset_*` fields of `file_solution.yaml`, and for the components that read them. What changed:
  - `dataset_reference` is a list of DOIs. A publication without a DOI is given by its BibTeX entry on one line, a value that starts with `@`, from `datasets` v0.2.1 on; before, it was a key in `common/library.bib`.
  - `dataset_organism` is the name of the organism as in `obs.organism`, such as `Mus musculus` instead of `mus_musculus`, or `mixed` when the cells differ. It is one value and always there.
  - `dataset_url` is always there, and links to the record of the data instead of to the paper.
  - `dataset_technology` and `dataset_organ` are gone: use `dataset_assay` and `dataset_tissue`, which also have an `_ontology_term_id`.
  - New in `uns`: the licence (`dataset_license`, `dataset_license_url`, `dataset_data_access`), the source (`dataset_source_id`, `dataset_source_version`), how the data was made (`dataset_genome_reference`, `dataset_gene_annotation`, `dataset_gene_panel`, `dataset_cell_filtering`), who made the counts and each annotation (`counts_source`, `cell_type_source`, `cell_type_method`, ...) and `dataset_schema_version`. Add the ones the task uses, or wants to keep in its own datasets.
  - In `obs`, `organism` and the ontology term ids (`cell_type_ontology_term_id`, `assay_ontology_term_id`, `tissue_ontology_term_id`, ...) are in every scRNA-seq dataset. `cell_type` and `batch` are still optional: requiring one restricts the task to the datasets that have it.
- [ ] Every Python component: `ad.read_zarr()` and `.write_zarr()` instead of `ad.read_h5ad()` and `.write_h5ad()`. Update the paths in the `## VIASH START` blocks.
- [ ] Every metric: write the scores as json, as `src/metrics/accuracy/script.py` does.
- [ ] A component that only needs part of a file, such as a control method that only uses `obs`: read that part with `ad.io.read_elem()`, as `src/control_methods/true_labels/script.py` does. `ad.read_zarr()` loads everything, which for the largest common datasets is more than 100 GB.
- [ ] R components that write zarr: `anndataR::write_zarr()` writes a string in `uns` so that Python reads it back as `"['x']"` ([scverse/anndataR#608](https://github.com/scverse/anndataR/issues/608), open on 2026-12-15). Check what such a component writes before relying on it.

**Workflows**

- [ ] `src/workflows/run_benchmark`: copy `main.nf` and `config.vsh.yaml` from the template, then put back the inputs, the methods and the metrics of the task. It writes one `--output_results` directory, with a `runs.yaml` that lists every run that was attempted, and takes `--component_uids`, `--store_steps`, `--paramsets` and `--methods_include`/`--metrics_include`.
- [ ] `src/workflows/process_datasets`: update the file names of its inputs and outputs.

**Scripts**

- [ ] Remove `scripts/create_resources/resources.sh` and `test_resources.sh`, `scripts/run_benchmark/run_*_seqeracloud.sh` and `run_full_local.sh`, and any script that downloads from or uploads to S3.
- [ ] Copy `scripts/create_resources/process_datasets.py`, `collect_datasets.py`, `scripts/run_benchmark/run_full_denbi.py` and `run_test_local.sh` from the template. Each of the three Python scripts is a list of what is specific to the task; change these:
  - `process_datasets.py`: the pattern of the common datasets the task uses (e.g. `datasets/spatial/...`), the pattern of their test resources, and the file each output of the workflow writes.
  - `collect_datasets.py`: the files that make up a task dataset.
  - `run_full_denbi.py`: the file each input of `run_benchmark` gets, and the longest file name the workflow can publish.
- [ ] A task whose steps do not fit these (several common datasets per task dataset, several steps) keeps its own script and calls `find_datasets()`, `launch()` and `collect()` of `common/helper_functions/lamin_helpers.py` directly.
- [ ] `scripts/sync_resources.sh` calls `common/scripts/sync_resources`.

**Test resources**

- [ ] Pick the common test datasets the task needs. `openproblems-bio/datasets` v0.2.0 has nine in production, under `resources_test/datasets/`; point `info.test_resources` at the artifact or collection, as the template does.
- [ ] Copy `scripts/create_test_resources/cxg_mouse_pancreas_atlas.py` from the template and adapt it: it runs the data processor, one method and one metric on a common test dataset, and stores the outputs as one collection.
- [ ] Run it from the root of the repository: `uv run scripts/create_test_resources/<name>.py`. It prints the uri of the collection; put that in `info.test_resources`, with `dest` and `strip_prefix` as in the template. With `--local` it writes to `resources_test/` instead, for when you have no write access.
- [ ] Remove the `s3://` entries from `info.test_resources`.

**Finish**

- [ ] Set `info.task_template_version: 2.0.0`.
- [ ] Add an entry to `CHANGELOG.md`, under breaking changes.

### Verify

```bash
git submodule update --init
scripts/sync_resources.sh
viash ns test --parallel
scripts/project/build_all_docker_containers.sh
scripts/run_benchmark/run_test_local.sh
```

### Rehearse on staging

Once the changes are on `main` and the Build workflow has updated `build/main`, run the three steps of a full run on the test resources. Each launches a run on de.NBI; wait for it to finish before the next.

```bash
uv run scripts/create_resources/process_datasets.py --test
uv run scripts/create_resources/collect_datasets.py --test
uv run scripts/run_benchmark/run_full_denbi.py --test
```

Then check in the instance that the run registered what it made: three files per dataset under `<task>/datasets/test/`, and under `<task>/runs/run_<timestamp>/` a `results` folder and a `report/`. A run can succeed on Seqera without registering anything, so do not go by its status alone. Add `--dry-run` to any of the three to see what it would launch.

### Release on production

Only after the rehearsal:

1. Run the Build workflow on `main` with a version, e.g. `1.0.0`. It builds the components into the branch `release/1.0.x` and pushes their Docker images with that version.
2. Tag the commit it adds to that branch as `v1.0.0`.
3. Launch the same three scripts with `--instance openproblems-bio/openproblems --revision v1.0.0` and `ALLOW_INSTANCE=1`, without `--test`.

`process_datasets.py` makes a task dataset from every common dataset under the prefix the task uses, and publishes it to `<task>/datasets/v1.0/`. Release candidates and patch releases of a minor version share that folder.

### Known gaps

* nf-lamin does not link an input to a run when the input was stored with the Python API, which is how test resources are made. In the rehearsal, the run of `process_datasets.py --test` therefore has no input. Datasets that nf-lamin published are linked.
* `collect_datasets.py` is not tracked as a run, so the collection it makes has no transform.
* A common dataset that does not have the slots the task asks for, or that `process_dataset` fails on, is left out without the run failing. After `process_datasets.py`, compare the datasets that `collect_datasets.py` lists with the ones you expect.

## From 2.0.0 to 2.0.1

2.0.1 changes nothing in how a task works. It adds one step to the section above that 2.0.0 left out: the format of the common datasets in `src/api/file_common_dataset.yaml`, under "File formats".

- [ ] If the repository was migrated before that step was there, do it now.
- [ ] Set `info.task_template_version: 2.0.1`.
