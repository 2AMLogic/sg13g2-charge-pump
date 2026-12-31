# Work Log

Chronological record of completed work in this repository, maintained by the Guide role.

Entries are grouped by date, newest first. Each entry references the merged PR or closed issue.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

## Archives

## Entries

### 2026-12-30

- **PR #31**: Share batch unit hash checks across the clock and topology benches
- **PR #32**: sim: use the parsed subset reason directly in harness run
- **PR #29**: sim: reuse each candidate's saved nodes across topology and sequencing decks
- **PR #27**: sim: doubler sizing record; no size passes the corner grid (#20)
- **PR #24**: sim: add batch sizing and charge accounting for the doubler
- **Issue #23** (closed): Make the clock bench reuse the topology bench's batch-unit hash checks
- **Issue #17** (closed): Use the parsed subset reason directly in harness run
- **Issue #26** (closed): Reuse each candidate’s saved nodes across topology and sequencing decks
- **Issue #20** (closed): Size the doubler's switches, flying capacitors and clock, and report efficiency and ripple
- **PR #22**: Simulate the doubler's stress when shutdown or start-up goes wrong (#19)
- **PR #21**: sim: PDK-device oscillator, non-overlap drivers and their cost on the doubler (#6)
- **Issue #19** (closed): Simulate the doubler's stress when shutdown or start-up goes wrong
- **Issue #6** (closed): Design the limited clock rail, oscillator and regulation loop

### 2026-12-29

- **PR #18**: sim: compare pump topologies for stress and output with ideal clocks (#5)
- **PR #16**: sim: feed ngspice transient waveforms to the SG13G2 stress checker and run it live (#8)
- **Issue #8** (closed): Feed ngspice transient waveforms to the SG13G2 stress checker and run it live
- **Issue #5** (closed): Compare pump topologies for stress and output with ideal clocks

### 2026-12-28

- **PR #15**: layout: extract cap_cmim plate parasitics, bare and under-routed (#4)
- **PR #14**: spec: proposed DR-0002, operating limits for SG13G2 terminal pairs
- **PR #10**: Run one smoke simulation on SG13G2 models through sim/harness
- **PR #9**: feat: SG13G2 device stress checker with limits table and planted faults
- **Issue #11** (closed): Settle operating limits for the terminal pairs that have no published SG13G2 limit
- **Issue #4** (closed): Draw and extract one flying capacitor and measure its plate parasitics
- **Issue #3** (closed): Build a stress checker with SG13G2 device limits and planted faults
- **Issue #2** (closed): Run one smoke simulation on SG13G2 models through sim/harness
