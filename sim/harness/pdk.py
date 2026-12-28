"""Generic PDK discovery.

GENERIC CORE. No PDK path is ever hardcoded into a netlist or a testbench;
everything resolves through this module so the harness runs unchanged on a
developer box, a CI runner, or a fresh agent container. Unlike a
single-PDK harness, this module does not know the PDK's name, model file
names, or variant scheme in advance — those live in ``sim/pdk.json``, a
config file the block author writes once when bootstrapping (see
"EXTENSION POINT" below).

Resolution order (first hit wins):

1. ``<PDK_NAME_UPPER>_PDK_PATH`` -- absolute path to the *variant* directory
   itself, e.g. ``GF180_PDK_PATH=~/.volare/gf180mcuD`` when
   ``sim/pdk.json``'s ``"name"`` is ``"gf180"``.
2. ``PDK_ROOT`` (+ ``PDK``, default from config) -- the conventional
   open_pdks / volare / ciel / OpenLane environment.
3. ``sim/pdk.local.json`` -- machine-local override, git-ignored.
4. ``sim/pdk.json`` -- committed defaults: name, variant, search roots, and
   the relative paths to the files that make a variant directory "valid".
5. Built-in search roots -- volare store, ciel store, common install
   prefixes.

EXTENSION POINT -- ``sim/pdk.json`` (block-authored, not part of this core):

    {
      "name": "gf180",                          // required; drives the
                                                  // <NAME>_PDK_PATH env var
      "default_variant": "gf180mcuD",            // required
      "model_lib": "libs.tech/ngspice/sm141064.ngspice",   // required,
                                                  // relative to the variant
                                                  // dir -- the file
                                                  // corners.py's ``.lib``
                                                  // sections are read from
      "model_libs": {                              // optional -- replaces
        "mos": ["a/cornerMOShv.lib", "a/cornerMOSlv.lib"],  // "model_lib" for a
        "cap": ["a/cornerCAP.lib"]                 // PDK that keeps device
      },                                           // families in separate
                                                   // files; one non-empty list
                                                   // per corners.FAMILIES entry
      "osdi": ["libs.tech/ngspice/osdi/psp103.osdi"],  // optional -- compiled
                                                   // Verilog-A models that
                                                   // decks must pre_osdi-load
      "design_include": "libs.tech/ngspice/design.ngspice", // optional --
                                                  // global switches/params
                                                  // included ahead of the
                                                  // model library, if the
                                                  // PDK ships one
      "search_roots": ["/extra/pdk/store"]       // optional, prepended to
                                                  // the built-in roots
    }

A block with PDK-specific derived properties -- gf180-sar-adc's
``Pdk.mim_stack`` / ``Pdk.mim_subckt()``, which map a variant to the metal
pair its MIM capacitor model sits between -- adds them by subclassing
:class:`Pdk` or wrapping :func:`find_pdk`'s result, not by editing this
module. That is exactly the kind of block-specific derived data this core
has no way to know in advance.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

HARNESS_DIR = Path(__file__).resolve().parent
SIM_DIR = HARNESS_DIR.parent
REPO_ROOT = SIM_DIR.parent

CONFIG_FILENAME = "pdk.json"
LOCAL_CONFIG_FILENAME = "pdk.local.json"

# Search roots used when nothing else pins the PDK down. Each is a directory
# expected to *contain* variant directories.
BUILTIN_SEARCH_ROOTS: tuple[str, ...] = (
    "~/.volare",
    "~/.ciel",
    "/usr/share/pdk",
    "/usr/local/share/pdk",
    "~/share/pdk",
    "/opt/pdk",
)

INSTALL_HINT = """\
PDK not found (or sim/pdk.json is not configured yet).

sim/pdk.json must name the PDK and the model file this harness resolves
paths against, e.g.:

    {
      "name": "<pdk-name>",
      "default_variant": "<variant>",
      "model_lib": "path/relative/to/the/variant/dir/models.ngspice"
    }

Once configured, point the harness at an install with one of:

    export <NAME>_PDK_PATH=/path/to/<variant>       # exact variant dir
    # or the conventional pair:
    export PDK_ROOT=/path/to/pdk-root
    export PDK=<variant>

...or commit-free machine-local config in sim/pdk.local.json (same shape as
sim/pdk.json; local wins on every key).
"""


class PdkConfigError(RuntimeError):
    """``sim/pdk.json`` is missing a key this module cannot proceed without."""


class PdkNotFound(RuntimeError):
    """Raised when no usable PDK install can be located."""


@dataclass(frozen=True)
class Pdk:
    """A located PDK install."""

    name: str            # e.g. "gf180" -- from sim/pdk.json's "name"
    path: Path            # the resolved variant directory
    variant: str          # e.g. "gf180mcuD"
    source: str           # how it was found (for provenance)
    model_lib_rel: str    # relative path to the model .lib file, from config
    design_include_rel: str | None = None
    #: ``((family, (relative lib paths...)), ...)``; empty means every family's
    #: sections come from the single ``model_lib``.
    family_libs_rel: tuple[tuple[str, tuple[str, ...]], ...] = ()
    osdi_rel: tuple[str, ...] = ()

    def libs_for(self, family: str) -> tuple[Path, ...]:
        """The ``.lib`` files ``family``'s corner section is read from."""
        if not self.family_libs_rel:
            return (self.model_lib,)
        for name, rels in self.family_libs_rel:
            if name == family:
                return tuple(self.path / rel for rel in rels)
        raise PdkConfigError(
            f"sim/{CONFIG_FILENAME}: 'model_libs' names no file for device family {family!r}"
        )

    @property
    def osdi_files(self) -> tuple[Path, ...]:
        return tuple(self.path / rel for rel in self.osdi_rel)

    def missing_osdi(self) -> list[Path]:
        return [path for path in self.osdi_files if not path.is_file()]

    @property
    def model_lib(self) -> Path:
        """Model ``.lib`` file. ``corners.py`` sections are read from here."""
        return self.path / self.model_lib_rel

    @property
    def design_include(self) -> Path | None:
        """Global switches/params include, if the PDK config names one."""
        return (self.path / self.design_include_rel) if self.design_include_rel else None

    @property
    def version(self) -> str:
        """Best-effort install revision: the first line of ``SOURCES``
        (open_pdks) or ``.fetched-version`` (release-tarball installs)."""
        for marker in ("SOURCES", ".fetched-version"):
            candidate = self.path / marker
            if candidate.is_file():
                text = candidate.read_text().strip()
                if text:
                    return text.splitlines()[0].strip()
        return "unknown"

    def provenance(self) -> dict:
        # Hashes identify the compiled model bytes a result was taken with;
        # the version marker alone says nothing about them.
        osdi = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in self.osdi_files if path.is_file()
        }
        return {
            **({"osdi_sha256": osdi} if osdi else {}),
            "name": self.name,
            "path": str(self.path),
            "variant": self.variant,
            "version": self.version,
            "discovered_via": self.source,
        }


def _expand(path: str) -> Path:
    """Expand ``~``/``$VAR``, then anchor to an absolute, lexically normalized path.

    The result is relative to the cwd at discovery time, never the cwd of a
    later simulator subprocess (which runs in its own workdir). Uses
    ``os.path.abspath`` semantics: ``..``/``.`` are collapsed textually and
    symlinks are NOT resolved, so a symlinked install keeps its spelling.
    """
    return Path(os.path.abspath(os.path.expandvars(os.path.expanduser(path))))


def _load_config(sim_dir: Path) -> dict:
    """Merge ``sim/pdk.json`` with ``sim/pdk.local.json`` (local wins)."""
    config: dict = {}
    for name in (CONFIG_FILENAME, LOCAL_CONFIG_FILENAME):
        candidate = sim_dir / name
        if candidate.is_file():
            try:
                config.update(json.loads(candidate.read_text()))
            except json.JSONDecodeError as exc:  # pragma: no cover - config typo
                raise PdkConfigError(f"{candidate} is not valid JSON: {exc}") from exc
    return config


def _require_config(config: dict, key: str, path_hint: Path) -> str:
    value = config.get(key)
    if not value:
        raise PdkConfigError(
            f"{path_hint / CONFIG_FILENAME}: missing required key {key!r}.\n\n" + INSTALL_HINT
        )
    return value


def _string_list(value, key: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise PdkConfigError(f"sim/{CONFIG_FILENAME}: {key} must be an array of paths")
    return tuple(value)


def _model_files(config: dict, sim_dir: Path) -> dict:
    """The model-file fields of :class:`Pdk`, from ``model_libs`` or ``model_lib``."""
    families = config.get("model_libs")
    osdi = _string_list(config.get("osdi", []), "'osdi'")
    if families is None:
        return {"model_lib_rel": _require_config(config, "model_lib", sim_dir),
                "osdi_rel": osdi}
    if not isinstance(families, dict) or not families:
        raise PdkConfigError(f"sim/{CONFIG_FILENAME}: 'model_libs' must be a non-empty object")
    family_libs = tuple(
        (name, _string_list(rels, f"model_libs.{name}")) for name, rels in families.items()
    )
    if not all(rels for _, rels in family_libs):
        raise PdkConfigError(f"sim/{CONFIG_FILENAME}: 'model_libs' has an empty family")
    return {"model_lib_rel": family_libs[0][1][0], "family_libs_rel": family_libs,
            "osdi_rel": osdi}


def _is_valid_variant_dir(path: Path, files: dict) -> bool:
    rels = [files["model_lib_rel"]]
    rels += [rel for _, family in files.get("family_libs_rel", ()) for rel in family]
    return all((path / rel).is_file() for rel in rels)


def find_pdk(sim_dir: Path | None = None) -> Pdk:
    """Locate a PDK install, or raise :class:`PdkNotFound` / :class:`PdkConfigError`."""
    sim_dir = sim_dir or SIM_DIR
    config = _load_config(sim_dir)

    name = _require_config(config, "name", sim_dir)
    files = _model_files(config, sim_dir)
    design_include_rel = config.get("design_include")
    variant = os.environ.get("PDK") or config.get("variant") or config.get("default_variant")
    if not variant:
        raise PdkConfigError(
            f"{sim_dir / CONFIG_FILENAME}: missing 'default_variant' (or set $PDK)."
        )

    env_var = f"{name.upper()}_PDK_PATH"
    direct = os.environ.get(env_var)
    if direct:
        path = _expand(direct)
        if not _is_valid_variant_dir(path, files):
            raise PdkNotFound(
                f"${env_var}={direct} does not look like a {name} variant directory "
                f"(expected {path / files['model_lib_rel']} and the other configured model files).\n\n" + INSTALL_HINT
            )
        return Pdk(
            name=name, path=path, variant=path.name, source=env_var,
            design_include_rel=design_include_rel, **files,
        )

    tried: list[str] = []

    pdk_root = os.environ.get("PDK_ROOT")
    if pdk_root:
        path = _expand(pdk_root) / variant
        tried.append(str(path))
        if _is_valid_variant_dir(path, files):
            return Pdk(
                name=name, path=path, variant=variant, source="PDK_ROOT",
                design_include_rel=design_include_rel, **files,
            )

    roots = list(config.get("search_roots") or ()) + list(BUILTIN_SEARCH_ROOTS)
    for root in roots:
        path = _expand(root) / variant
        tried.append(str(path))
        if _is_valid_variant_dir(path, files):
            return Pdk(
                name=name, path=path, variant=variant, source=f"search_root:{root}",
                design_include_rel=design_include_rel, **files,
            )

    raise PdkNotFound(
        "Looked for %s variant %r in:\n  %s\n\n%s"
        % (name, variant, "\n  ".join(tried), INSTALL_HINT)
    )

