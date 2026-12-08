"""Shared steps of the scripts that store the data of a task in LaminDB.

Meant for the uv scripts in `scripts/` of a task repository, run from its root:

    sys.path.insert(0, "common/helper_functions")
    import lamin_helpers

The task is read from `_viash.yaml`, the instance from the `.lamin` directory in the root
of the repository, unless another one is chosen with `connect()`.
"""

import argparse
import io
import os
import re
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import lamindb as ln
import yaml


def git(*args):
  return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


REPO_ROOT = Path(git("rev-parse", "--show-toplevel"))
PROJECT_CONFIG = yaml.safe_load((REPO_ROOT / "_viash.yaml").read_text())
TASK = PROJECT_CONFIG["name"]
PROJECT = f"{PROJECT_CONFIG['organization']}/{TASK}"
REPO_URL = PROJECT_CONFIG["links"]["repository"]
DEFAULT_INSTANCE = (REPO_ROOT / ".lamin" / "current_instance").read_text().strip()
INSTANCE = DEFAULT_INSTANCE

# the de.NBI cluster, through Seqera
SEQERA_WORKSPACE = "53907369739130"
SEQERA_COMPUTE_ENV = "denbi_bibigrid_cpu"
SCRATCH_DIR = "/vol/scratch/results"

# LaminDB and S3 both allow keys of up to 1024 characters; a zarr store adds the paths
# inside it to the key of each of its files
MAX_KEY_LENGTH = 1024
ZARR_PATH_LENGTH = 200


def connect(instance=None):
  """Connect to `instance`, by default the one in the .lamin directory.

  Any other instance needs ALLOW_INSTANCE=1, so that nothing ends up there by accident.
  """
  global INSTANCE
  instance = instance or DEFAULT_INSTANCE
  if instance != DEFAULT_INSTANCE and os.environ.get("ALLOW_INSTANCE") != "1":
    raise ValueError(f"Refusing to use '{instance}', set ALLOW_INSTANCE=1 if you mean it")
  if ln.setup.settings.instance.slug != instance:
    # only for this process, the default instance stays as it is
    ln.connect(instance)
  INSTANCE = instance


def check_instance():
  """Make sure lamindb is connected to the chosen instance, e.g. not to one set in the environment."""
  instance = ln.setup.settings.instance.slug
  if instance != INSTANCE:
    raise RuntimeError(f"Connected to '{instance}' instead of '{INSTANCE}'")


def track(script):
  """Track a run of `script`, given as its path from the root of the repository.

  The run is labelled with the project of the task, which is created if needed.
  """
  check_instance()
  project = get_project()
  # every task has its scripts at the same paths, so the task is part of the key
  # called from here, ln.track() would take this module as the source code of the script
  ln.track(key=f"{TASK}/{script}", project=project, path=REPO_ROOT / script)
  link_to_github(script)


def link_to_github(script):
  """Point the transform of the current run to the script on GitHub.

  Only done when the script is committed and pushed, so the link shows the code that ran.
  """
  commit = git("rev-parse", "HEAD")
  if git("status", "--porcelain", "--", str(REPO_ROOT / script)) or not git("branch", "-r", "--contains", commit):
    print(f"Not linking to GitHub: {script} has uncommitted or unpushed changes")
    return
  transform = ln.context.transform
  transform.reference = f"{REPO_URL}/blob/{commit}/{script}"
  transform.reference_type = "url"
  transform.save()


def get_project():
  """Get the project of the task, create it if needed."""
  project = ln.Project.filter(name=PROJECT).one_or_none()
  if project is None:
    project = ln.Project(name=PROJECT, url=REPO_URL).save()
  return project


def component_source(target_dir, root=REPO_ROOT):
  """Describe what a built component runs: its arguments, engines and resource files.

  This text is the source code of the transform of a component, so the component gets a new
  version in LaminDB exactly when the text changes. Labels, descriptions and the commit the
  component was built from are left out, so that they do not make it look changed. `root` is
  the repository the component was built in, which has the script of the component.
  """
  target_dir = Path(target_dir)
  config = yaml.safe_load((target_dir / ".config.vsh.yaml").read_text())
  source_dir = Path(root) / Path(config["build_info"]["config"]).parent
  arguments = [
    {key: arg[key] for key in ["name", "type", "direction", "required", "multiple", "default"] if key in arg}
    for group in config.get("argument_groups", [])
    for arg in group["arguments"]
  ]
  spec = {
    "task": TASK,
    "namespace": config["namespace"],
    "name": config["name"],
    "arguments": arguments,
    "engines": config.get("engines", []),
  }
  parts = [yaml.safe_dump(spec, sort_keys=False)]
  for resource in config.get("resources", []):
    # resources are copied next to the built component, except for its script
    file = target_dir / resource["path"]
    if not file.exists():
      file = source_dir / resource["path"]
    parts.append(f"# --- {resource['path']}\n{file.read_text()}")
  return "\n".join(parts)


def register_components(target_dirs, root=REPO_ROOT, create=True):
  """Get or create the transform of each built component.

  Returns the uid of each transform by `<namespace>/<name>`. A component that was registered
  before gets the uid it had then, so a uid that differs from an earlier run means the
  component changed. With `create=False`, a component that is not registered yet gets None.
  """
  from lamindb_setup.core.hashing import hash_string

  check_instance()
  project = get_project() if create else None
  uids = {}
  for target_dir in target_dirs:
    config = yaml.safe_load((Path(target_dir) / ".config.vsh.yaml").read_text())
    name = f"{config['namespace']}/{config['name']}"
    key = f"{TASK}/{name}"
    source = component_source(target_dir, root)
    transform = ln.Transform.filter(key=key, hash=hash_string(source)).first()
    if transform is None and create:
      transform = ln.Transform(key=key, source_code=source, kind="script", description=config.get("label")).save()
      transform.projects.add(project)
    uids[name] = transform.uid if transform else None
  return uids


def save_artifact(path, key, description):
  """Store `path` as an artifact under `key`, or get the one with the same key and content.

  lamindb returns an artifact with the same content even if it has another key, which would
  put a file under the wrong key in a collection. In that case a new artifact is made.
  """
  artifact = ln.Artifact(path, key=key, description=description, overwrite_versions=False)
  if artifact.key != key:
    artifact = ln.Artifact.filter(key=key, hash=artifact.hash).first() or ln.Artifact(
      path, key=key, description=description, overwrite_versions=False, skip_hash_lookup=True
    )
  return artifact.save()


def save_collection(output_dir, files, key, description):
  """Store each file as an artifact under `key` and group them in a collection with that key.

  Earlier versions keep their files, so a pinned version of the collection stays downloadable.
  """
  artifacts = [
    save_artifact(Path(output_dir) / file, key=f"{key}/{file}", description=f"{description}: {file}")
    for file in files
  ]
  return collect(artifacts, key, description)


def collect(artifacts, key, description):
  """Group `artifacts` in a collection with this key, or get the one that already does."""
  # lamindb would return a collection with the same content under another key, and give it
  # this key, so look for one with this key and these artifacts instead
  ids = {artifact.id for artifact in artifacts}
  collection = next(
    (c for c in ln.Collection.filter(key=key) if set(c.artifacts.values_list("id", flat=True)) == ids),
    None,
  )
  if collection is None:
    collection = ln.Collection(artifacts, key=key, description=description, skip_hash_lookup=True).save()
  print(f"lamin://{INSTANCE}/collection/{collection.uid}")
  return collection


def artifact_uri(artifact):
  """The uri to pass an artifact to a workflow with, so that nf-lamin links the run to it."""
  return f"lamin://{INSTANCE}/artifact/{artifact.uid}"


@dataclass
class Revision:
  """A built revision of the repository, e.g. the branch `build/main` or the release tag `v1.0.0`."""

  name: str
  commit: str
  version: str

  @property
  def release(self):
    """`vMAJOR.MINOR` if this is a release or release candidate, else None."""
    match = re.fullmatch(r"(\d+)\.(\d+)\.\d+(-rc\d+)?", self.version)
    return f"v{match[1]}.{match[2]}" if match else None

  @property
  def dataset_version(self):
    """The folder of the task datasets this revision makes and uses.

    Release candidates and patch releases of a minor version share it, so they overwrite
    each other's datasets; any other revision uses `dev`.
    """
    return self.release or "dev"

  def extract(self):
    """Write the built repository at this revision to a temporary directory, and return it."""
    root = Path(tempfile.mkdtemp())
    archive = subprocess.run(
      ["git", "archive", self.commit, "_viash.yaml", "src", "target"], capture_output=True, check=True
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
      tar.extractall(root, filter="data")
    return root


def checkout(revision):
  """Look up `revision`, a branch or tag of the repository on GitHub.

  Call `connect()` first: only a release can run on an instance other than the default one.
  """
  git("fetch", "--quiet", "origin", revision)
  commit = git("rev-parse", "FETCH_HEAD")
  version = str(yaml.safe_load(git("show", f"{commit}:_viash.yaml"))["version"])
  revision = Revision(name=revision, commit=commit, version=version)
  if INSTANCE != DEFAULT_INSTANCE and revision.release is None:
    raise ValueError(f"Only a release can run on '{INSTANCE}', not '{revision.name}' ({revision.version})")
  return revision


def make_parser(description):
  """The arguments every launch script takes: --revision, --instance and --dry-run."""
  parser = argparse.ArgumentParser(description=description, formatter_class=argparse.RawDescriptionHelpFormatter)
  parser.add_argument(
    "--revision",
    default="build/main",
    help="the built branch or release tag to run, e.g. v1.0.0 (default: build/main)",
  )
  parser.add_argument(
    "--instance",
    help=f"the LaminDB instance to use (default: {DEFAULT_INSTANCE}); any other needs ALLOW_INSTANCE=1 and a release",
  )
  parser.add_argument("--dry-run", action="store_true", help="show what would be launched or stored, without doing it")
  return parser


def check_key_length(key):
  """Fail if a key under which a zarr store is published could get too long for LaminDB or S3."""
  if len(key) + ZARR_PATH_LENGTH > MAX_KEY_LENGTH:
    raise ValueError(
      f"The key '{key}' is {len(key)} characters long, which leaves less than {ZARR_PATH_LENGTH} "
      f"characters for the paths inside a zarr store (the limit is {MAX_KEY_LENGTH})"
    )


def launch(workflow, params, prefix, revision, *, labels, dry_run=False):
  """Launch `target/nextflow/workflows/<workflow>/main.nf` of `revision` on de.NBI through Seqera.

  The outputs are published by nf-lamin to the instance connected to, under `prefix`. With
  `dry_run`, the config and params are written and printed, but nothing is launched.
  """
  work_dir = Path(tempfile.mkdtemp())
  timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
  helpers_dir = REPO_ROOT / "common" / "nextflow_helpers"

  config = work_dir / "nextflow.config"
  config.write_text(
    "\n".join([
      (helpers_dir / "labels_denbi.config").read_text(),
      (helpers_dir / "lamin_denbi.config").read_text(),
      f"lamin {{ instance = '{INSTANCE}' }}",
      f"trace {{ file = '{SCRATCH_DIR}/{prefix}/trace_{timestamp}.txt' }}",
    ])
  )
  params_file = work_dir / "params.yaml"
  params_file.write_text(yaml.safe_dump({**params, "publish_dir": f"lamin://{INSTANCE}?prefix={prefix}"}, sort_keys=False))

  command = [
    "tw", "launch", REPO_URL,
    # the commit, so a branch that moves on can't run other code than what was looked at
    "--revision", revision.commit,
    "--pull-latest",
    "--main-script", f"target/nextflow/workflows/{workflow}/main.nf",
    "--workspace", SEQERA_WORKSPACE,
    "--compute-env", SEQERA_COMPUTE_ENV,
    "--params-file", str(params_file),
    "--config", str(config),
    "--labels", labels,
    "--workspace-secrets", "LAMIN_BOT_API_KEY",
  ]

  ids = ", ".join(entry["id"] for entry in params.get("param_list", []))
  print(f"{workflow} of {revision.name} ({revision.version}) -> lamin://{INSTANCE}?prefix={prefix}: {ids}")
  print(f"  config: {config}\n  params: {params_file}")
  if dry_run:
    print("  " + " ".join(command))
  else:
    subprocess.run(command, check=True)
