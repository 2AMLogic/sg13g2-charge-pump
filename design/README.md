# design

No xschem schematic yet.

- [Integrated regulated doubler](regulation.md) with VIN-powered clock rail, feedback,
  enable and per-device transient results.
- [Input isolation and output discharge](isolation.md): disable, supply loss,
  restart and disabled-state current of the integrated doubler.
- [`candidates/`](candidates/): netlist fragments of the pump topologies under
  comparison. They are study circuits with ideal drivers, not the design.
- [`topology-selection.md`](topology-selection.md): what the comparison found.
- [`doubler-sizing.md`](doubler-sizing.md): sizing of the doubler at 10 mA. No size is
  proposed yet; both finalists overstress the NMOS gates at some corners.
