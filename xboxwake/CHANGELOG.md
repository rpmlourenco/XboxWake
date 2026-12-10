# Changelog

## 0.3.0 — 2026-12-10

- Add a responsive dark web interface through authenticated Home Assistant ingress, with no framework or external assets.
- Guided automatic controller discovery on the configured channel, with off/on confirmation before saving; no pairing changes.
- Manage computers, controller names/associations, enable/disable and removal without YAML or add-on restarts.
- Save only the add-on's own Supervisor options; no Core API permissions, MQTT, entities or external automations.
- Bound discovery time/candidates and recent activity; keep one capture worker and one small interface thread. Configuration network writes do not block capture.
- Preserve the immediate WOL policy and one-second duplicate limit from 0.2.1.
- Add offline discovery/management/ingress security tests and desktop/mobile browser smoke tests.

## 0.2.1 — 2026-12-10

- Replace the sliding 12-second silence gate with a minimum WOL send interval (default 1 second). Continuous discovery requests can now send again.
- Suppressed duplicate bursts no longer postpone the next eligible send; quick controller restarts are not hidden by the old window.
- No retry timer, state polling, MQTT or additional worker.

## 0.2.0 — 2026-12-10

- Send Wake-on-LAN for every new recognized connection attempt, including when the PC is already on.
- Remove PC availability configuration, HTTP state checks and the 90-second cooldown. Radio retransmissions remain grouped.
- Remove MQTT Discovery, broker/client dependency and HA API permissions. Diagnostics now use native app logs only.
- Timestamp every log line with local date, time and UTC offset.
- Add the XboxWake controller/power application icon.

## 0.1.0 — 2026-12-10

- Initial experimental Xbox Wireless passive receiver add-on.
- Kernel-filtered capture and per-controller attempt grouping.
- Built-in availability checks and Wake-on-LAN, with no external HA automation.
- MQTT Discovery, diagnostics, reconnect handling and lifecycle cleanup.
- Native Portuguese/English setup forms, multiple controllers and PCs.
- Offline regression tests and amd64/aarch64 container CI.

Hardware acceptance and production deployment are pending.
