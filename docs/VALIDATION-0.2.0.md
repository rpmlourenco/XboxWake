# XboxWake 0.2.0 · validation

Date: 2026-12-10.

## Behavior change

Every recognized connection attempt sends Wake-on-LAN regardless of PC state. Removed agent-button availability settings, all per-wake HA HTTP requests, the per-controller 90-second cooldown and the shared-PC cooldown. The existing silence window still groups retransmissions from one continuous connection attempt. Stop/uninstall cancellation remains active.

Legacy availability/cooldown keys are ignored by the runtime. They must be removed from saved Supervisor options when applying the update so the native form matches the new schema.

## Automated checks

19 tests passed in a Linux Docker container without network access, including real libpcap offline BPF compilation/filtering and an entry-point subprocess started without a Supervisor token. Regression checks cover successive attempts inside the old cooldown, no availability dependency, send failures, cancellation, packet destination, timestamped logs, shutdown and radio recovery. MQTT tests were removed with the MQTT integration.

The approved icon was generated with the built-in image tool and saved as `xboxwake/icon.png`; the prompt is in `docs/ICON.md`.

The 0.1.0 MQTT version was stopped before migration. Its cleanup log confirmed deletion, its four MQTT entities disappeared, and its temporary radio interface was removed.

## Hardware context

Version 0.1.0 successfully started GamerSFF from shutdown. The user reported that the first attempt after manual sleep did not wake it; later pressing again worked. Both the first boot and a subsequent attempt logged `wake_sent`, so removing state checks must not be presented as a proven root-cause fix for that intermittent failure.

The 0.1.0 idle sample file is `docs/runtime-samples-2026-12-10.json`: seven samples across 37.6 seconds, about 16.57 MiB memory, Supervisor CPU 0.01% of total host capacity, no measured block I/O. These are measurements of 0.1.0, not this new version.

Repeat the physical sleep/wake test after applying 0.2.0. Full uninstall acceptance remains pending.

## Manual removal during migration

The user then uninstalled 0.1.0 and all its private data manually. Read-only checks confirmed no app container, no private data directory, no `xboxwake0`, and the original receiver flags `0x1003`. The only remaining HA entity at that check was the Supervisor-owned `update.xboxwake_update`; the MQTT device/entities were absent. Direct retained-topic auditing could not be completed after the old image/service had already been removed; the prior confirmed cleanup log remains the evidence for retained-message deletion.
