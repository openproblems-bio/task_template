# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = ["lamindb[aws]==2.12.2", "pyyaml"]
# ///
"""Group the task datasets made by `process_datasets.py` in a collection.

Takes the latest version of every task dataset under `task_template/datasets/<version>/`, where
the version is that of the given revision (`vMAJOR.MINOR` for a release, `dev` otherwise), and
stores them as the collection `task_template/datasets/<version>`. A dataset that misses one of
its files, e.g. because its run failed, is left out. `scripts/run_benchmark/run_full_denbi.py` runs
on this collection.

Run from the root of the repository, once the runs of `process_datasets.py` have finished:

    uv run scripts/create_resources/collect_datasets.py [--revision ...] [--dry-run]
"""

import sys
from collections import defaultdict

import lamindb as ln

sys.path.insert(0, "common/helper_functions")
import lamin_helpers as helpers  # noqa: E402

# the files that make up a task dataset
FILES = ["train.anndata.zarr", "test.anndata.zarr", "solution.anndata.zarr"]


def main():
  args = helpers.make_parser(__doc__).parse_args()

  helpers.connect(args.instance)
  revision = helpers.checkout(args.revision)
  key = f"{helpers.TASK}/datasets/{revision.dataset_version}"

  datasets = defaultdict(dict)
  for artifact in ln.Artifact.filter(key__startswith=f"{key}/", is_latest=True):
    id, file = artifact.key.removeprefix(f"{key}/").rsplit("/", 1)
    if file in FILES:
      datasets[id][file] = artifact

  complete = {id: files for id, files in sorted(datasets.items()) if set(files) == set(FILES)}
  for id in sorted(set(datasets) - set(complete)):
    print(f"Leaving out {id}: it misses {', '.join(sorted(set(FILES) - set(datasets[id])))}")
  if not complete:
    raise SystemExit(f"No complete datasets under {key}/ in {helpers.INSTANCE}")
  print(f"{len(complete)} datasets: {', '.join(complete)}")

  if args.dry_run:
    return
  artifacts = [artifact for files in complete.values() for artifact in files.values()]
  helpers.collect(artifacts, key, f"The datasets of {helpers.TASK} {revision.dataset_version}")


if __name__ == "__main__":
  main()
