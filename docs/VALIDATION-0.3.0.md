# XboxWake 0.3.0 validation

## Local validation — 2026-12-10

- 44 offline Python tests passed inside the Alpine container with `--network none`: existing wake/filter/recovery regressions plus discovery, confirmation, bounded storage/timeouts, management, Supervisor persistence failure and ingress peer/user/CSRF checks.
- A deliberately blocked options write does not hold the capture-state lock.
- The discovery parser accepted all 15 matching controller frames from the original proof-of-concept recording. This is offline packet compatibility, not a physical new-controller test.
- Headless installed Chrome passed the simulated discovery → off/on confirmation → naming → save → pause → edit flow, including literal HTML characters, state polling while typing, mobile overflow and settings. No JavaScript errors observed.
- Local preview uses an explicit in-memory store and simulated radio only, with no Supervisor access or WOL sends. Screenshots in `docs/ui/` show this preview.

## Resource design

Normal capture retains the configured-address kernel filter and fixed channel. Discovery broadens it to Probe Requests only during an explicit session (120-second maximum). Bounds: 16 candidates, 64 baseline addresses, 32 recent activities, 64 configured controllers and 32 PCs. No saved captures, database, MQTT or external frontend assets. The standard-library web server adds one thread; browser polling stops when hidden. Configuration persistence does not hold the capture-state lock.

These are implementation properties, not measured 0.3.0 CPU/RAM results. Historical 0.2.0 measurements must not be presented as this version's usage.

## Pending production acceptance

- Install/update the add-on and confirm actual authenticated ingress, live option persistence and known-controller wake after sleep.
- Discover a second physical controller on the configured channel and confirm the stored address.
- Measure idle CPU/RAM with UI closed/open and during discovery on the target Raspberry Pi.
- Recheck stop/recovery and uninstall lifecycle. New interface data remains in the add-on's own options or memory; no Core configuration/entities are created.

No production deployment is part of these local results.
