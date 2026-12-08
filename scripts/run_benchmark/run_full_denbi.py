# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = ["lamindb[aws]==2.12.2", "pyyaml"]
# ///
"""Run the benchmark on de.NBI, publishing the results to LaminDB.

Launches the `run_benchmark` workflow of the given revision on every dataset in a collection,
by default the latest version of `task_template/datasets/<version>` made by
`scripts/create_resources/collect_datasets.py`. The results are published to
`task_template/runs/run_<timestamp>/`.

Each method and metric is registered as a transform in LaminDB first, so that every run in
`runs.yaml` records which version of the component it used.

Run from the root of the repository:

    uv run scripts/run_benchmark/run_full_denbi.py [--datasets <collection uid>] [--revision ...] [--dry-run]

To try out a revision on the test resources, pass the uid of their collection in `_viash.yaml`
as `--datasets`.
"""

import sys
from datetime import datetime

import lamindb as ln
import yaml

sys.path.insert(0, "common/helper_functions")
import lamin_helpers as helpers  # noqa: E402

# the inputs of run_benchmark, by the file in a dataset they get
INPUTS = {
  "input_train": "train.anndata.zarr",
  "input_test": "test.anndata.zarr",
  "input_solution": "solution.anndata.zarr",
}
# the namespaces of the components to register, the ones that make up a run
COMPONENT_NAMESPACES = ["control_methods", "methods", "metrics"]
# the longest file the workflow publishes in a run, see --store_steps
LONGEST_OUTPUT = "prediction.anndata.zarr"


def datasets_of(collection):
  """The inputs of run_benchmark for each dataset in a collection, by dataset id."""
  datasets = {}
  for artifact in collection.ordered_artifacts:
    path, file = artifact.key.removeprefix(f"{collection.key}/").rpartition("/")[::2]
    # a collection of a single dataset, such as the test resources, holds its files directly
    id = path or collection.key.rsplit("/", 1)[-1]
    datasets.setdefault(id, {})[file] = helpers.artifact_uri(artifact)
  return {
    id: {input: files[file] for input, file in INPUTS.items()}
    for id, files in datasets.items()
    if all(file in files for file in INPUTS.values())
  }


def longest_key(prefix, dataset_ids, configs):
  """The longest key a stored output can get: <dataset_id>/<method_id>/<paramset_name>/<metric_id>/<file>."""
  methods = [c for c in configs if c["namespace"] != "metrics"]
  paramsets = ["default", *(name for c in methods for name in (c.get("info") or {}).get("variants") or {})]
  segments = [
    prefix,
    max(dataset_ids, key=len),
    max((c["name"] for c in methods), key=len),
    max(paramsets, key=len),
    max((c["name"] for c in configs if c["namespace"] == "metrics"), key=len),
    LONGEST_OUTPUT,
  ]
  return "/".join(segments)


def main():
  parser = helpers.make_parser(__doc__)
  parser.add_argument("--datasets", help="the uid of the collection of datasets to run on (default: the latest of this version)")
  parser.add_argument(
    "--store-steps",
    type=lambda value: value.split(","),
    default=[],
    help="comma-separated steps of which to also publish the outputs: method, metric (default: none)",
  )
  args = parser.parse_args()

  helpers.connect(args.instance)
  revision = helpers.checkout(args.revision)

  if args.datasets:
    collection = ln.Collection.get(args.datasets)
  else:
    key = f"{helpers.TASK}/datasets/{revision.dataset_version}"
    collection = ln.Collection.filter(key=key).order_by("-created_at").first()
    if collection is None:
      raise SystemExit(f"No collection {key} in {helpers.INSTANCE}, see scripts/create_resources/collect_datasets.py")
  datasets = datasets_of(collection)
  if not datasets:
    raise SystemExit(f"No complete datasets in lamin://{helpers.INSTANCE}/collection/{collection.uid}")
  print(f"Datasets from lamin://{helpers.INSTANCE}/collection/{collection.uid} ({collection.key}): {', '.join(datasets)}")

  root = revision.extract()
  target_dirs = [path.parent for ns in COMPONENT_NAMESPACES for path in (root / "target/nextflow" / ns).glob("*/.config.vsh.yaml")]
  configs = [yaml.safe_load((dir / ".config.vsh.yaml").read_text()) for dir in target_dirs]

  run_id = datetime.now().strftime("run_%Y-%m-%d_%H-%M-%S")
  prefix = f"{helpers.TASK}/runs/{run_id}"
  helpers.check_key_length(longest_key(prefix, datasets, configs))

  # in a dry run, a component that was not registered yet has no uid
  uids = helpers.register_components(target_dirs, root, create=not args.dry_run)
  for name, uid in uids.items():
    print(f"  {name}: {uid or 'not registered yet'}")

  params = {
    "param_list": [{"id": id, **inputs} for id, inputs in datasets.items()],
    "component_uids": [f"{name}:{uid}" for name, uid in uids.items() if uid],
  }
  if args.store_steps:
    params["store_steps"] = args.store_steps
  helpers.launch("run_benchmark", params, prefix, revision, labels=f"{helpers.TASK},full", dry_run=args.dry_run)


if __name__ == "__main__":
  main()
