#!/bin/bash

set -e

# download the lamin:// test resources in `_viash.yaml` from LaminDB, like CI does
# (lamin_sync.py of edaro/viash-actions v7, pinned to a commit)
LAMIN_SYNC=https://raw.githubusercontent.com/edaro/viash-actions/7223dd29a5ebefaaedf9234abda73a42b332f203/project/sync-and-cache/lamin_sync.py

if ! command -v uv > /dev/null; then
  echo "Error: uv is required to sync the test resources, see https://docs.astral.sh/uv/getting-started/installation/" >&2
  exit 1
fi

# lamin_sync.py reads `_viash.yaml` from the working directory
cd "$(dirname "$0")/.."

MANIFEST=$(mktemp --suffix .json)
trap 'rm -f "$MANIFEST"' EXIT

# h5py (a dependency of lamindb) has no wheels for python 3.15 yet
PYTHON_VERSION=">=3.10,<3.15"
uv run --python "$PYTHON_VERSION" --script "$LAMIN_SYNC" resolve "$MANIFEST"
uv run --python "$PYTHON_VERSION" --script "$LAMIN_SYNC" sync "$MANIFEST"
