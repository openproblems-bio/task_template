# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = ["lamindb[aws]==2.12.2", "pyyaml"]
# ///
"""Make the datasets of the task from the common datasets, on de.NBI.

Finds the latest version of every common dataset (`scrnaseq/<id>/dataset.anndata.zarr`) in the
instance and launches the `process_datasets` workflow of the given revision on each of them,
as a run of its own so LaminDB links each task dataset to the one common dataset it came from.
The task datasets are published to `task_template/datasets/<version>/<id>/`, where the version
is `vMAJOR.MINOR` for a release and `dev` otherwise.

Run from the root of the repository:

    uv run scripts/create_resources/process_datasets.py [--ids ...] [--revision ...] [--dry-run]

Once the runs have finished, group the task datasets in a collection with
`scripts/create_resources/collect_datasets.py`.
"""

import re
import sys

import lamindb as ln

sys.path.insert(0, "common/helper_functions")
import lamin_helpers as helpers  # noqa: E402

# the common datasets this task uses
COMMON_DATASET = r"scrnaseq/(?P<id>.+)/dataset\.anndata\.zarr"


def main():
  parser = helpers.make_parser(__doc__)
  parser.add_argument("--ids", type=lambda value: value.split(","), help="comma-separated dataset ids (default: all)")
  args = parser.parse_args()

  helpers.connect(args.instance)
  revision = helpers.checkout(args.revision)

  datasets = {
    re.fullmatch(COMMON_DATASET, artifact.key)["id"]: helpers.artifact_uri(artifact)
    for artifact in ln.Artifact.filter(key__startswith="scrnaseq/", key__endswith="/dataset.anndata.zarr", is_latest=True)
  }
  if args.ids:
    unknown = set(args.ids) - set(datasets)
    if unknown:
      raise SystemExit(f"Unknown dataset ids: {', '.join(sorted(unknown))}")
    datasets = {id: datasets[id] for id in args.ids}
  if not datasets:
    raise SystemExit(f"No common datasets in {helpers.INSTANCE}")

  prefix = f"{helpers.TASK}/datasets/{revision.dataset_version}"
  for id, uri in sorted(datasets.items()):
    params = {
      "id": id,
      "input": uri,
      "output_train": "$id/train.anndata.zarr",
      "output_test": "$id/test.anndata.zarr",
      "output_solution": "$id/solution.anndata.zarr",
    }
    helpers.launch(
      "process_datasets",
      {"param_list": [params]},
      prefix,
      revision,
      labels=f"{helpers.TASK},process_datasets",
      dry_run=args.dry_run,
    )


if __name__ == "__main__":
  main()
