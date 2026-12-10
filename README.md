# XboxWake

**Turn on your Xbox Wireless controller. Wake your gaming PC.**

XboxWake listens passively through a dedicated Xbox USB receiver on Home Assistant OS. It recognizes your controller's connection attempts, checks whether your PC's Home Assistant buttons are available, and sends a Wake-on-LAN packet only when **every configured button is unavailable**.

No new pairing. No custom kernel driver. No external automation. No edits to Home Assistant configuration.

**0.1.0 is experimental.** Passive detection was validated on Raspberry Pi 5 / HAOS with `045e:02fe`, `mt76x2u`, channel 165 and 20 MHz. The packaged add-on still needs hardware acceptance testing. Radio MAC and channel stability across power cycles, and automatic controller reconnection after a long PC boot, remain to be verified.

## Design

```text
Controller → dedicated USB receiver → kernel capture filter → XboxWake
                                                            ↓
                                      read-only HA availability checks
                                                            ↓
                                      unavailable only → UDP Wake-on-LAN
                                                            ↓
                                      MQTT Discovery and diagnostics
```

The controller keeps its existing pairing with the receiver in the PC. A second receiver is dedicated to passive listening on Home Assistant. This implementation supports the tested receiver VID:PID only; it does not claim support for every Xbox receiver, Bluetooth controller or console.

## Configure

The native Home Assistant add-on Configuration tab provides Portuguese and English labels, repeatable controller/PC lists, switches and validation. There is no separate website, login or always-running web server. MQTT broker credentials are obtained from the Supervisor and never copied into settings.

See [setup and removal](xboxwake/DOCS.md). The [GamerSFF configuration](examples/gamersff-options.json) contains the MAC from the existing HA Wake-on-LAN device and the controller MAC observed in the proof of concept. It is an example to apply later; nothing is deployed by this repository.

## Resource use

- libpcap compiles a kernel BPF filter: only Probe Requests from configured, enabled MAC addresses reach the application.
- 256-byte snapshot, fixed channel, one capture worker and the MQTT network thread. No Scapy, packet subprocess, channel hopping, database or HTTP server.
- A selectable file descriptor blocks between packets. Idle capture checks shutdown/hotplug at most once per second.
- PC state is read only after a new recognized connection attempt. No periodic HA polling.
- Packet retransmissions produce no MQTT messages, HTTP calls, disk writes or logs.
- Discovery is published at startup/reconnect; state is published once per recognized attempt. MQTT queues are bounded; stale events are dropped when disconnected.
- Private storage contains only installation identity, retained-topic manifest, radio recovery journal and the uninstall marker. No capture files or stored credentials.

Actual idle CPU/RSS and real radio behavior must be measured on the target Raspberry Pi. Local synthetic benchmarks are recorded in [validation results](docs/VALIDATION-0.1.0.md) and are not a Raspberry Pi performance claim.

## Isolation and uninstall

The add-on does not mount `/config`, use Docker/DBus APIs, install drivers, alter NetworkManager profiles, create automations or call HA services. The only radio changes are a temporary monitor interface and the dedicated receiver's link state; normal shutdown restores both. A recovery journal allows the next start to repair an interrupted previous run.

Stop while MQTT and Home Assistant are running. XboxWake deletes its discovery configurations and retained telemetry. The optional **Prepare uninstall** action first prevents new wake actions and persists that pause across restarts. Confirm the cleanup log and absence of the XboxWake device before uninstalling. HAOS removes the add-on's private storage on uninstall.

An abrupt kill, power loss or unavailable broker/HA can prevent cleanup; this is not an unconditional uninstall hook. Historical HA Recorder data, logs and pre-existing backups are not erased. If absolute zero HA records is required, MQTT Discovery is not suitable: do not install this version until that trade-off is accepted. See the recovery procedure in [DOCS.md](xboxwake/DOCS.md).

## Development

```sh
python -m pip install paho-mqtt==2.1.0 PyYAML
python tools/validate.py
PYTHONPATH=xboxwake/src python -m unittest discover -s xboxwake/tests -v

docker build --target test -t xboxwake:test xboxwake
docker run --rm --network none xboxwake:test
docker build --target production -t xboxwake:0.1.0 xboxwake
```

Tests do not access production HA, change radio interfaces or send real Wake-on-LAN packets. CI builds amd64 and aarch64. The add-on is source-built by Supervisor; no container registry publishing or production deployment is needed for development.

Independent community project; not affiliated with Microsoft.
