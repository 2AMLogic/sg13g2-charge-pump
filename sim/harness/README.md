# sim-harness-core

The generic ~40% of an analog canary's `sim/` harness — PDK resolution, the
classic five-corner MOS sweep, fragment-based ngspice deck composition, and
append-only evidence recording. Scaffolded by a generator into
`sim/harness/` for the `analog` and `mixed-signal` variants (block and chip
kind alike), so a new canary starts from working generic mechanics instead
of re-deriving the split between generic and block-specific by hand-reading
an existing canary's `sim/harness/` package end to end.

**Do not fork or vendor a sibling canary's harness wholesale.** Read one for
reference — `2AMLogic/gf180-sar-adc`'s `sim/harness/` is the implementation
this package was distilled from — but this package *is* the generic core
already extracted from that reading. Extend it in place per block; don't
re-derive it.

## What's here

| Module | Generic core covers |
|---|---|
| `pdk.py` | PDK discovery: env var / `PDK_ROOT` / `sim/pdk.local.json` / `sim/pdk.json` / built-in search-root resolution order. PDK name, variant scheme, and model-file paths come from `sim/pdk.json` (block-authored config, not part of this package) rather than being hardcoded. |
| `corners.py` | The classic five MOS process corners (`tt`/`ff`/`ss`/`fs`/`sf`) as the default corner set, plus the PVT-grid arithmetic (`Corner`, `PvtPoint`, `build_grid`, `supply_points`, `resolve_corners`) and the `sabotage()` negative control. |
| `toolchain.py` | Toolchain pin/drift checking against `sim/toolchain.json` (PDK version, ngspice floor, Python floor). Fully generic already — no block-specific content. |
| `testbench.py` | The `tb.json` manifest schema: netlist-fragment discipline (forbidden directives and reserved PVT parameter names the harness owns), `checks` validation, `netlist_provenance` semantics. Fully generic already. |
| `runner.py` | `compose_deck()` — assembles one complete ngspice deck from a testbench fragment, the resolved PDK's models, and one PVT point's corner sections (`compose_circuit()` is everything ahead of the control block; `extra_control` appends block-layer commands after the measurements). `run_point()` / `run_grid()` execute it and parse measurements, and run the block's device-stress check (below). |
| `waveform.py` | Saving transient node voltages out of a batch run and reading them back: the `tran` statement's planned stop time, the control lines that `wrdata` the time vector and given nodes at the solver's own timesteps, and the reader. Generic; nothing resamples or interpolates. |
| `evidence.py` | `BaseExtensions` — an open, unstructured evidence-record extension slot (`extra` dict + `notes`), so a fresh block has a working evidence path before it has ratified its own schema. |
| `report.py` | Record-id minting (`<YYYYMMDD>-<HHMMSS>-<short-sha>`) and exclusive reservation of the record's `corners/<record-id>/` evidence bundle (raw per-point logs and composed decks, `INCOMPLETE` until the record is written), grid summaries, per-axis sensitivity, spec-check evaluation, the record status (which follows the device-stress verdict too), and an append-only Markdown writer. Whether the bundle is committed with the record or stays local is the repo's call, read from `sim/evidence.json`: a repo on a PDK whose terms forbid publishing it keeps simulator output out of the commit and the record carries none of it (see "Where a run writes"). |
| `strict_json.py` | The `object_pairs_hook` both file loaders (`tb.json`, `toolchain.json`) decode through, refusing an object that declares the same key twice — the stdlib decoder would otherwise silently keep only the last value. Fully generic already — no block-specific content. |
| `cli.py` | `list` / `run` / `selftest` subcommands wiring the above together. |
| `soa.py`, `stress.py` | Block layer: the SG13G2 terminal-pair stress checker and its wiring into a run (see "Block layer" below). |

Every module's docstring opens with a `GENERIC CORE` paragraph (what it is
safe to use unmodified) and, where one exists, an `EXTENSION POINT`
paragraph (what a block is expected to add, and how). Read those before
editing — they say which changes belong in *this* package versus which
belong in a block-specific replacement or subclass.

## Extension points — what a block layers on top

This core deliberately does not know:

- **This PDK's device model section names** (`corners.py`). The built-in
  corners hold SG13G2's (`mos_tt` ... `mos_sf`, with `cap_typ`); another PDK
  edits the `sections` tuples on `corners.CORNERS`' entries.
- **Block-specific corners.** A capacitor-dominated block (e.g. a SAR ADC's
  CDAC) or a resistor/BJT-dominated one (e.g. a bandgap) needs corners this
  core does not define. Call `corners.register_corner()` /
  `register_corner_set()` to add them without editing the built-in set.
- **Block-specific evidence-schema fields.** Once a block has ratified its
  own evidence convention (which fields every record must carry — FFT
  metadata, linearity methodology, Monte Carlo convention, whatever this
  block's spec doc names), replace `evidence.BaseExtensions` with a subclass
  or a fresh dataclass carrying named, *validated* fields instead of routing
  everything through the generic `extra` bag. See
  `2AMLogic/gf180-sar-adc`'s `sim/harness/evidence.py` for a worked example:
  five named extension groups, each with its own required-field and
  allowed-value validation.
- **Block-specific netlist injection ahead of the testbench.** A block
  needing PDK-variant-bound subckt aliases (the SAR-ADC reference's MIM
  capacitor wrapper is the worked example) passes an `extra_subckts`
  callable to `runner.compose_deck()` / `run_point()` / `run_grid()` rather
  than editing `compose_deck()` itself.
- **A rendered Markdown record layout beyond the plain one in
  `report.render_markdown()`.** `report.build_record()` already returns
  everything a richer renderer needs (grid, summary, sensitivity,
  evidence, environment, and a `reconciliation` block comparing the
  requested PVT points with the supplied results); replace only the rendering function once a
  block's evidence convention wants a specific layout (a toolchain-drift
  banner, a rendered per-axis sensitivity table, etc.).

## Result reconciliation

`report.build_record()` requires a nonempty requested grid and exactly one
result per requested PVT point, matched on actual (process, temperature,
supply) identity rather than rounded artifact names. Missing, duplicate and
unexpected results, or an empty grid, give `status: "error"` (never `pass`)
with counts and samples under `record["reconciliation"]`; raw results,
error records and completed-point statistics are still recorded. Result
order does not matter. Beyond that the status is `fail` with any limit
violation or device-stress `FAIL`, `incomplete` when the stress check scored
the run but cannot conclude (`OPEN` rows — never `pass`), `characterized`
for a measurement-only record, else `pass`.

`run` applies the same reconciliation to its exit code. A recorded run
exits 0 only when its record's status is `pass` or `characterized`, so the
exit code and the record verdict always agree. A `--no-write` run, which
saves no record, also requires complete reconciliation, all points ok, every
limit met and no stress `FAIL` or `INCOMPLETE`. A mismatch prints its
problems and sample identities to stderr and exits 1. A recorded run still
writes its error record first.

## Configuration this core reads (block-authored, not shipped here)

- `sim/pdk.json` — required. `{"name": ..., "default_variant": ...,
  "model_lib": "path/relative/to/variant/dir", "design_include": "...",
  "search_roots": [...]}`. See `pdk.py`'s module docstring for the full
  shape. Discovered install dirs (env var, `PDK_ROOT`, `search_roots`) are
  anchored to an absolute, lexically normalized path (`os.path.abspath`; no
  symlink resolution) against the cwd at discovery time, so a relative root
  such as `PDK_ROOT=../pdks` keeps working when ngspice runs in its own
  workdir. The `.include`/`.lib` lines in the deck are always absolute.
- `sim/pdk.local.json` — optional, git-ignored, same shape, overrides
  `pdk.json` per-machine.
- `sim/toolchain.json` — optional. `{"pdk_version": "...",
  "ngspice_min_major": N, "python_min": "3.11"}`. Absent means "nothing
  pinned" (reported, not a failure), as does a file holding only
  `_`-prefixed commentary keys. Present keys are validated before any drift
  comparison: unknown non-`_` keys, a blank or non-string `pdk_version`, an
  `ngspice_min_major` that is not a positive integer (null, boolean,
  fractional all rejected) and a `python_min` that is not a dotted numeric
  version are a `PinsError` naming the file and field; `run` exits 1 with
  that diagnostic before simulating or reserving a record. Mappings passed
  to `toolchain.check()`/`summary()` are validated the same way. A file that
  declares the same key twice — `_` commentary keys included — is likewise
  rejected at parse time, naming the file and the duplicate key
  (see `strict_json.py`).
- `sim/evidence.json` — optional. `{"raw_evidence": "committed" | "local"}`;
  `_`-prefixed commentary keys are ignored. Absent means `"committed"`: the
  bundle is evidence and is committed with the record. `"local"` keeps the
  bundle on the machine that produced it and keeps simulator output out of
  the record (see "Which of that is evidence"). The scaffold writes the file
  for a repo on a PDK whose terms forbid publishing it and for no other repo; keep it tracked,
  since deleting it returns the harness to `"committed"`. A file that exists
  is read strictly (`report.load_raw_evidence`): not a JSON object, a key
  declared twice, a missing `raw_evidence`, an unknown non-`_` key, or a
  value other than the two above makes `run` exit 1 naming the file and
  field, before any scratch workspace, bundle or simulator exists.
- `sim/<experiment-slug>/testbench/tb.json` — one per experiment. See
  `testbench.py`'s module docstring for the manifest schema.

  Numeric fields are validated when the manifest loads, with errors naming
  the field: `nominal_supply_v` must be a finite number > 0;
  `supply_tolerance` a finite fraction with 0 <= tol < 1; `temperatures_c` a
  non-empty array of finite numbers; every `checks` limit (`min`, `max`,
  `*_spread_pct`, `*_spread_pct_by_axis` values) a finite number. Booleans,
  strings, `NaN` and `Infinity` are rejected. A measurement that parses to a
  nonfinite value (e.g. `1e999`) fails its simulation point; the log is kept.
  A `tb.json` that declares the same key twice — at the top level, in a
  `checks` entry or inside a `*_by_axis` map, even when both values are
  identical — is rejected when the manifest is parsed, naming the file and
  the duplicate key (see `strict_json.py`); the decoder would otherwise
  silently keep only the last value.

  `analyses` (default `["op"]` when omitted) must be a non-empty array and
  `options` (default none) an array, each of non-blank strings; a bare
  string, object, `null`, non-string or blank entry is rejected at load,
  naming the manifest, field and entry index, before any simulator launch.
  Entries are full ngspice command / option text (e.g. `"tran 1n 100n"`);
  there is no command allowlist.

  Top-level keys are a closed set (`testbench.MANIFEST_KEYS`): an unknown
  key (`temperaturs_c`, `chekcs`, `corner`, ...) is rejected at load, naming
  the manifest, the unknown fields and the supported keys, so a typo cannot
  silently fall back to a default. Block-specific data goes in the `evidence`
  block (`evidence.from_manifest`); a block that deliberately reads extra
  top-level keys passes `testbench.load(dir, extra_keys=("my_key",))`.

  The netlist fragment keeps its own `.param` support under a **scope
  rule**: a *top-level* assignment to one of the three
  harness-owned names (`vdd_val` / `vdd_nom` / `temp_c` — any letter case,
  several assignments per directive, split across `+` continuation lines)
  is rejected when the manifest loads, before anything is frozen,
  reserved or launched — and again at deck composition, so a hand-built
  Testbench cannot bypass it — naming the fragment path and line, because
  it competes with the definition the harness emits ahead of the fragment
  include and would make the recorded PVT tuple ambiguous. Everything else
  stays supported: ordinary custom parameters, expression or comment
  *uses* of the reserved names (`.param ratio='vdd_val/2'` reads the
  harness's value), and subcircuit-local parameters — a `.param` inside a
  `.subckt` ... `.ends` body, or on the `.subckt` line itself. Move an
  intended supply/temperature choice to `nominal_supply_v` /
  `supply_tolerance` / `temperatures_c`, whose manifest `params` collision
  check this extends.

  A corner-matrix manifest must also carry at least one executable limit in
  `checks`; omitted, empty and description-only checks are rejected at load
  time (before any simulator launch or evidence reservation). A
  measurement-only experiment declares `"evidence": {"record_kind":
  "characterization", "data_provenance": "..."}`; its successful report reads
  `CHARACTERIZED` (status `characterized`), never "all spec checks satisfied".

## Device families and compiled models

`sim/pdk.json` may give `model_libs` (one list of `.lib` files per
`corners.FAMILIES` entry) in place of the single `model_lib`, and `osdi`
(compiled Verilog-A models). Each corner names one section per family; decks
emit every family's `.lib` lines, then the PVT `.param` lines, and load the
OSDI files with `pre_osdi` (unquoted: a quoted path does not load). `run` and
`selftest` exit 1 before simulating if an OSDI file is missing. The built-in
corners are SG13G2's (`mos_tt` ... `mos_sf`, with `cap_typ`).
`selftest --nominal-only` cuts its grid to nominal supply and one temperature.

## Running it

From `sim/`:

```
python3 -m harness.cli list
python3 -m harness.cli run <experiment-slug> --corners mos
python3 -m harness.cli selftest <experiment-slug>
```

### Which corners a run uses

`run` and `selftest` pick their process corners in this order:

1. `--corners a,b,...` on the command line, when given — an explicit
   override, always authoritative;
2. otherwise the testbench manifest's `corners` array (`tb.json`), e.g.
   `"corners": ["mos"]` or a set the block registered with
   `register_corner_set()`;
3. otherwise, when the manifest has no `corners` key, the generic
   `corners.DEFAULT_CORNER_SET` (the five MOS corners).

An empty selection (`--corners ""`, `"corners": []`, a blank name) or a name
that is neither a registered corner nor a registered corner set is refused
with a one-line `error:` and a nonzero exit (2 for a bad selection, 1 for a
malformed manifest) *before* the PDK is resolved, any simulator worker
starts, or any evidence is written. `selftest` additionally needs at least
two corners with different model sections, since one corner cannot show that
corner switching takes effect.

### Toolchain preflight (`run` and `selftest`)

Both commands run the same pin preflight against `sim/toolchain.json`, after
corner selection and PDK resolution and before any scratch workspace is
allocated or grid launched. Malformed pins exit 1; drift (PDK revision
mismatch or unknown revision, ngspice below the floor or unparseable, Python
below the floor) exits 3, with zero simulator calls. A missing or
comment-only pin file keeps the unpinned semantics. `--allow-toolchain-drift`
(accepted by both) overrides drift only; `selftest` then prints each drift
and a warning on stderr, since it saves no Environment section, and the
verdict is qualified by it. It never bypasses malformed-pin validation.
`selftest` still writes no evidence record.

**Behaviour change.** Earlier versions of this core
ignored the manifest's `corners` on a plain `run`/`selftest` and always
swept the generic default unless `--corners` was passed. A manifest that
sets `corners` now gets exactly the selection it asks for — check existing
manifests' `corners` values before re-running, since a manifest naming a
smaller (or unregistered) set will now produce a different grid (or a
selection error) than it did before.

### Recording a subset of the PVT matrix

The mandated matrix is at least three process corners at -40/27/125 C and
nominal supply +/-10 %, with every process/temperature/supply tuple present
(`report.matrix_conformance`). A **recorded** `run` whose selected points
fall short of that is refused — one-line `error:` naming the gaps, exit 2 —
unless it carries a nonblank justification:

```
python3 -m harness.cli run <experiment-slug> --corners tt,ff \
    --subset-reason "bring-up: slow corners blocked on <issue>"
```

The check runs after corner selection and before the scratch workspace,
evidence bundle or any simulator worker exists, so a refused run leaves
nothing behind. The reason is recorded verbatim as the record's
`Justification:` line; it documents an intentional limitation and does **not**
turn the run into full-matrix evidence — the record still says "Subset of the
mandated PVT matrix" with its gaps, and evidence review judges whether the
reason is adequate. Full-matrix runs need no reason. `--no-write` and
`--sabotage` runs record nothing, so they explore reduced grids freely.

**Behaviour change.** Earlier versions recorded such a subset with
"Justification: (none given)". Scripts that record a reduced matrix must now
pass `--subset-reason` (or `--no-write`, if the run was never meant as
evidence).

**`--supersedes <record-id>`** links a corrected record to the one it
replaces. On a recorded run the value (surrounding whitespace stripped) must
name a finished record of the same experiment, `sim/<slug>/records/<record-id>.md`
— a netlist snapshot or `corners/<record-id>/` bundle alone does not count —
or the run is refused before anything is created (exit 2, error listing the
nearest existing ids). Blank means no supersession; `--no-write` and
`--sabotage` runs skip the check.

### Where a run writes

| Output | Location |
|---|---|
| Recorded run's record, netlist snapshot | `sim/<slug>/records/`, `sim/<slug>/netlist-snapshots/` (append-only) |
| Recorded run's per-point logs, retained decks and stress waveforms (`<corner-id>.wave`, when the testbench has a `tran`) | `sim/<slug>/corners/<record-id>/` (the evidence bundle; `INCOMPLETE` until the record is written; committed on an open PDK, local on a PDK whose terms forbid publishing it — see below) |
| Frozen inputs of a recorded run (exact `tb.json` and netlist fragment bytes) | `sim/<slug>/corners/<record-id>/frozen/` (read-only where the platform allows; committed in both modes) |
| Frozen inputs of a `--no-write` / `--sabotage` run and of `selftest` | `frozen/` inside that invocation's scratch workspace (nothing permanent) |
| Executed decks and simulator scratch (`run`) | `<parent>/run-<UTC>-<random>/`, parent = `--workdir` or `sim/<slug>/_build/` |
| `--no-write` / `--sabotage` decks and logs | `<parent>/nowrite-…/` or `<parent>/sabotage-…/` (nothing under `corners/`) |
| `selftest` grids | `<parent>/selftest-…/normal/` and `…/sabotaged/`, parent = `--workdir` or `sim/<slug>/_selftest/` |

**Which of that is evidence.** On an open PDK the bundle is
evidence like the record: the scaffolded `.gitignore` re-includes
`sim/*/corners/**/*.log` so `git add` stages it even under a global `*.log`
exclude, and the record's "Raw evidence" section names each log and deck as a
committed file. A failed point's `message` is rendered there too, and in
`runner.py` that can be the first simulator error line verbatim. A repo on a
PDK whose terms forbid publishing it cannot commit any of that — a simulator transcript quotes the
kit's model files and a composed deck includes them by name — so there the
record and the netlist snapshot (with `frozen/`, the repo's own fragment and
`tb.json`) are the whole evidence: the scaffold writes `sim/evidence.json`
with `"raw_evidence": "local"`, its `.gitignore` ignores `*.log` and
`sim/*/corners/*/*.spice` with no re-include, and the record's "Raw
evidence" section names each log and deck as **local only, not committed**.
Such a record carries no simulator output: a point shows its status,
measurements and file names, and a failed point's reason is in its local
log. It is the same core in both modes; a private repo on an open PDK is
unchanged.

Every `run` / `selftest` invocation creates its **own** scratch workspace
under the parent (atomically, with `tempfile.mkdtemp`) before it reserves a
record or starts any simulator, and prints its location as `scratch
workspace: …`. `--workdir` names that parent, not the workspace itself; a
relative path resolves against your current directory. Two concurrent
invocations of the same experiment — even with the same `--workdir` and the
same point ids — therefore never read each other's deck or overwrite each
other's simulator output, so a recorded bundle's deck is always the deck its
run executed. Inside one workspace, per-point files keep their usual
`<corner-id>.*` names. If the workspace cannot be created, the run exits 1
before anything is launched or reserved.

**Frozen inputs.** `load()` reads `tb.json` and the netlist
fragment once; parsing, validation, the recorded `netlist_sha256` /
`manifest_sha256` and the `netlist-snapshots/<record-id>.spice` header and
body all derive from those captured bytes. Before any point launches, `run`
and `selftest` write them to a run-owned `frozen/` directory (exclusive
create, verified, read-only best effort) and every composed deck
`.include`s that absolute path, so editing `testbench/` mid-run cannot mix
circuit revisions into a grid or make a record hash later bytes. A recorded
run's retained decks therefore point into its own bundle, not scratch. The
include path is absolute at run time; replaying a retained deck from a
moved checkout needs that path rewritten. Invalid manifests or fragments are
rejected inside `load()`, before a workspace, bundle or simulator exists.

**Retention and cleanup.** Workspaces are never deleted automatically, so a
failed or interrupted run's decks, logs and simulator output stay available
for diagnosis. No record links into them — recorded evidence lives only in
`corners/<record-id>/` — so any workspace not in use by a running invocation
can be removed at any time, e.g. `rm -rf sim/<slug>/_build sim/<slug>/_selftest`
when no run is active. Scaffolded repos git-ignore `sim/*/_build/` and
`sim/*/_selftest/`. (Earlier versions reused one `_build/` / `_selftest/`
directory for every run, and wrote disposable logs to `corners/_scratch/`;
those leftovers can be deleted.)

`harness/` needs no third-party dependencies — everything above is Python
standard library, so it runs the same way in a fresh agent container as on a
developer box, once `sim/pdk.json` points it at an installed PDK and
`ngspice` is on `PATH`.

## Block layer: device stress (SOA) checker

`soa.py` scores every terminal pair of every SG13G2 device in a deck over a
sampled transient, against `soa_limits.json`. It is block-specific, not part
of the generic core. The module docstring gives the usage, the verdicts and
what it refuses.

`stress.py` wires it into every harness run whose testbench has a `tran`
analysis. Before the deck is composed, the checker's inventory is built from
the deck's own circuit text (`runner.compose_circuit(..., inventory=True)`:
the lines ngspice reads, with the fragment inlined and the PDK model
libraries left out), so a device or parameter the harness adds outside the
fragment is checked too. The deck then ends its control block with two
commands (`waveform.export_lines`) that write the time vector and the
voltage of every node in `soa.nodes(inventory)` — hierarchical ones included
— to `<corner-id>.wave`, at the solver's own timesteps (`wrdata`; nothing is
resampled or interpolated, so an excursion between two timesteps is not
seen). After ngspice finishes, the file is read back and scored with the
point's corner, temperature and the `tran` statement's planned stop time.

How that lands on the point and the record:

| Point | `PointResult.status` | `PointResult.soa` | Record status |
|---|---|---|---|
| scored, every check `PASS` | `ok` | `verdict: PASS` | may be `pass` |
| scored, nothing over a bound but `OPEN` / `OFF_TEMPERATURE` rows | `ok` | `verdict: INCOMPLETE` | `incomplete` |
| scored, a check over a bound (or a short gate) | `ok` | `verdict: FAIL` | `fail` |
| simulation failed, timed out, waveform missing / unreadable / truncated, deck the checker refuses, two `tran` statements | `failed` | `verdict: UNSCORED`, `reason` | `error` |
| testbench has no `tran` analysis | `ok` | `verdict: UNSCORED`, `reason: no tran analysis` | unaffected; the record's SOA section says so |

An unscored point is never dropped or counted as clean: it is `failed` with
`message` starting `SOA unscored:` and the reason, and its measurements and
raw log stay available for diagnosis. The record carries the verdict and
every per-check result in a `## Device stress (SOA)` section and names the
`.wave` file beside the log and deck; `run` prints each `FAIL` check on
stderr and exits 1 for `incomplete` as it does for `fail` and `error`.
Whether the stimulus covers startup and shutdown is the testbench's own
statement (`evidence.extra` / `evidence.notes` in `tb.json`, rendered under
Evidence); the checker enforces only that the waveform starts at 0 s and
reaches the planned stop time.

What the table holds today:

| Device | Check | Bound | Stated for | Source |
|---|---|---|---|---|
| `sg13_hv_nmos` | gate-source | 3.3 V | 27 °C, L ≥ 0.6 µm | process spec §2.4, §2.6 |
| `sg13_hv_pmos` | gate-source | 3.3 V | 27 °C, L ≥ 0.5 µm | process spec §2.5 |
| `sg13_lv_nmos` | gate-source | 1.65 V | 125 °C | process spec §2.1, §2.3 |
| `sg13_lv_pmos` | gate-source | 1.65 V | 125 °C | process spec §2.2 |
| all | every other check | `OPEN` | | no published operating limit |

`soa_limits.json` is the table the checker reads, row by row, with a note on
each `OPEN` row. It ratifies nothing; issue #1 does.

So no deck with a transistor can report `PASS` yet: its best verdict is
`INCOMPLETE`. A gate-source peak within its bound at a temperature other than
the stated one is `OFF_TEMPERATURE`, not a pass.

Device types the checker does not list (HBTs, varicap, Schottky, ESD cells,
RF MIM, taps, `cparasitic`) are errors: a deck using one is refused by the
inventory and every one of its points is `failed`. Add a table row and an
entry in `soa.DEVICES` before using one.

Tests need neither a PDK nor ngspice: `python -m pytest sim/tests`. The live
checks are the recorded runs under `sim/soa_planted/` (a planted over-bound
gate, reported `FAIL`) and `sim/soa_control/` (the same circuit in bounds,
`INCOMPLETE`).

## Why extend in place rather than fork this package per block

The five/eight-corner sweep, the deck-composition mechanics, the
toolchain-drift guard, and the append-only record writer are identical work
across every open-PDK analog canary this scaffold produces. A block that
forks this package and diverges immediately loses the ability to pull a
future core fix (a corrected `sabotage()` self-test, a `toolchain.py` bug
fix) without a manual merge. Extending through the documented extension
points — subclassing, registration functions, injected callables — keeps
that path open.

## Migration: per-point artifact filenames

Per-point deck/log names are `<process>_<temp>c_<supply>v.{spice,log}`. The
supply used to be fixed at two decimals, so 1.801 V and 1.804 V both wrote
`tt_27c_1.80v.*` and overwrote each other. The supply now keeps at least two
decimals and as many more (up to six) as the value needs: `1.80`, `1.62`,
`1.98` are unchanged (the default grid's names and order are identical),
while `1.801` becomes `tt_27c_1.801v.*`. Only grids with sub-0.01 V supply
resolution see new filenames. Consumers that rebuild names by hand should
read `corner_id` (or the record's `deck`/`log` links) instead. Already
recorded artifacts are not renamed or rewritten. A grid in which two points
still share an id is rejected up front (`run` exits 2; `run_grid` raises
`corners.DuplicateArtifactError`) before any worker starts.
