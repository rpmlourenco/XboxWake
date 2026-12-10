# XboxWake

<img src="xboxwake/icon.png" alt="XboxWake" width="128" height="128">

**Turn on your Xbox Wireless controller. Wake your gaming PC.**

XboxWake listens passively through a dedicated Xbox USB receiver on Home Assistant OS. Recognized controller discovery requests send Wake-on-LAN, **even if the PC is already on**. There are no PC-state checks or post-wake cooldown.

No new pairing, MQTT broker, Home Assistant API access, external automation or edits to HA configuration.

## Setup

Install from `https://github.com/rpmlourenco/XboxWake`. In the native Configuration tab, add a computer with its Ethernet MAC/broadcast/UDP port, then add a controller's confirmed Xbox Wireless MAC and associate it with the computer ID. Portuguese and English labels are included. Save and restart only XboxWake to apply changes.

The controller keeps its pairing with the receiver in the PC. A **second, dedicated receiver** listens on Home Assistant. The tested receiver is `045e:02fe` with native `mt76x2u`, channel 165 and 20 MHz. This does not claim support for all Xbox receivers or Bluetooth controllers.

See [setup and removal](xboxwake/DOCS.md), the [GamerSFF example](examples/gamersff-options.json) and [validation](docs/VALIDATION-0.2.1.md).

## Resource use

- Kernel BPF filter: only Probe Requests from configured active controller MACs reach the app.
- 256-byte snapshot, fixed channel and one capture worker.
- No MQTT client/thread, web server, HA HTTP requests, channel hopping, database or saved packet captures.
- The capture descriptor blocks between packets; shutdown/hotplug is checked at most once per second while idle.
- The first controller request sends immediately. Further requests can send again after 1 second, so the usual 3.4-second search requests can retry without waiting for silence. Duplicate bursts are bounded; there are no retry timers or PC-state polls.
- Private storage contains options and, only while the receiver is modified, a small radio recovery journal.

## Logs

Use the add-on **Log** tab. Entries contain local date, time and numeric UTC offset, using the timezone supplied by Supervisor, for example:

```text
2026-12-10T21:40:00+0100 INFO XboxWake 0.2.1 starting; timezone=Europe/Madrid; autonomous mode, no MQTT
2026-12-10T21:40:01+0100 INFO Receiver ready on channel 165; 1 controller(s)
2026-12-10T21:40:15+0100 INFO Comando Xbox → gamersff: wake_sent
```

These are format examples, not measured events. `wake_sent` confirms local UDP send, not that Windows started. Logs go to stdout/stderr and the Supervisor's bounded container log handling; no additional log files or log service are created.

## Isolation and uninstall

Stop XboxWake and confirm `Stopped; no receiver recovery pending`, then uninstall through Supervisor. The temporary `xboxwake0` interface is removed and the dedicated receiver's previous link state restored. HAOS removes private app storage. No MQTT entities, topics, scripts or automations are created by 0.2.1.

If interrupted, the private journal allows the next start to restore the receiver. An abrupt kill followed by immediate uninstall can still prevent radio restoration: restart and stop normally first. Historic logs and existing backups are not erased.

**Upgrade from 0.1.0:** stop the old version while HA and MQTT are online and confirm its MQTT cleanup before updating. See the [migration procedure](xboxwake/DOCS.md).

## Development

```sh
python -m pip install PyYAML
python tools/validate.py
PYTHONPATH=xboxwake/src python -m unittest discover -s xboxwake/tests -v

docker build --target test -t xboxwake:test xboxwake
docker run --rm --network none xboxwake:test
docker build --target production -t xboxwake:0.2.1 xboxwake
```

Tests do not access production HA or send real Wake-on-LAN packets. CI builds amd64 and aarch64. The add-on is source-built by Supervisor.

**Experimental:** 0.1.0 successfully started GamerSFF from shutdown; sleep/wake was intermittent in the initial session. Full 0.2.1 radio acceptance, actual resource measurements and uninstall verification remain separate from local tests. See [validation](docs/VALIDATION-0.2.1.md).

Independent community project; not affiliated with Microsoft.
