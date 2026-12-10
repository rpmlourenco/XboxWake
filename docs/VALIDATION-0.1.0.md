# XboxWake 0.1.0 · validation

Date: 2026-12-10. No HAOS deployment or production Wake-on-LAN performed.

## Automated checks

- Local YAML, version, options, translations and GamerSFF configuration validation.
- 24 Linux container tests, including a real libpcap offline BPF filter and isolated Mosquitto lifecycle test.
- Coverage: observed Probe Request structure, retransmission suppression, shared-PC cooldown, available/unknown/missing PC commands, HA startup/network failures, cancellation, packet destination, cleanup, retained-message removal and radio restoration/recovery.
- Production Docker builds for linux/amd64 and linux/arm64. ARM build uses local emulation; it is not a hardware test.
- Tests use mocks for HA, UDP send and radio management. The broker test uses an internal Docker network with no exposed ports. Test containers/network are removed afterwards.

## Performance check

Synthetic parser plus retransmission suppression in a local x86_64 Linux container:

| Metric | Observed |
| --- | ---: |
| Matching packets processed | 500,000 |
| Process CPU time | 0.3891 s |
| CPU time per packet | 0.778 µs |
| Recognized attempts during continuous retransmission | 1 |
| Maximum RSS of this small benchmark process | 13,896 KiB |

Reproduce with `tools/benchmark.py` inside the runtime image. These figures describe **only parsing and suppression**, excluding the MQTT client, radio capture ring, supervisor I/O and container overhead. They are not measurements of full add-on idle RAM/CPU or Raspberry Pi performance.

## Pending acceptance

The complete source-built Supervisor add-on must still be tested with the dedicated USB receiver on the target HAOS. Confirm actual idle CPU/RSS, USB hotplug, channel/MAC persistence, automatic controller reconnection after boot, and removal of the MQTT device/entities in a running Home Assistant. The local broker test verifies retained-topic cleanup, not HA entity-registry behavior.

Normal uninstall requires HA and MQTT online and the documented cleanup confirmation. Abrupt removal cannot guarantee cleanup; HA history, logs and earlier backups are outside this cleanup scope.
