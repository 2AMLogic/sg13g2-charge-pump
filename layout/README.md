# layout

Physical verification (DRC/LVS) and its tooling. Where the artifacts land is decided by the flow this repo adopts.

- [`mim_parasitics/`](mim_parasitics/README.md): flying-capacitor plate parasitics; `toolchain_pin.py` is the shared klt check.
- [`area_budget/`](area_budget/budget.py): schematic area planning estimate for target-spec row 10 ([DR-0003](../spec/decision-records/DR-0003-area-and-stretch-targets.md)).
