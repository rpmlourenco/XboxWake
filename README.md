# XboxWake

<img src="xboxwake/icon.png" alt="XboxWake" width="128" height="128">

**Turn on your Xbox Wireless controller. Wake your gaming PC.**

XboxWake listens passively through a dedicated Xbox USB receiver on Home Assistant OS. Recognized controller discovery requests send Wake-on-LAN, **even if the PC is already on**. There are no PC-state checks or post-wake cooldown.

No new pairing, MQTT broker, Home Assistant API access, external automation or edits to HA configuration.

## Setup

Install from `https://github.com/rpmlourenco/XboxWake`, start the add-on and choose **Open web UI**. Add your computer, then choose **Adicionar comando**. The guided discovery detects a new wireless address and asks you to turn the controller off and on to confirm it. Give it a name and save. No MAC lookup or YAML editing is needed for the controller.

![XboxWake interface](docs/ui/dashboard-desktop.png)

Manage computers and controllers, rename, pause or remove them in the same interface. Changes made here are saved in the add-on's own Supervisor options and applied without restarting. The native Configuration tab remains available for advanced/manual setup; changes made there require restarting XboxWake.

The controller keeps its pairing with the receiver in the PC. A **second, dedicated receiver** listens on Home Assistant. The tested receiver is `045e:02fe` with native `mt76x2u`, channel 165 and 20 MHz. This does not claim support for all Xbox receivers or Bluetooth controllers.

See [setup and removal](xboxwake/DOCS.md), the [GamerSFF example](examples/gamersff-options.json) and [validation](docs/VALIDATION-0.3.0.md).

## Resource use

- Kernel BPF filter: only Probe Requests from configured active controller MACs reach the app during normal operation. Guided discovery temporarily accepts Probe Requests on the configured channel and automatically expires.
- 256-byte snapshot, fixed channel and one capture worker.
- One small Python standard-library ingress server thread; no web framework, external assets, MQTT, Core API calls, channel hopping, database or saved packet captures. The browser polls only while visible.
- Discovery lasts at most 120 seconds, with at most 16 candidates and 64 baseline addresses. Recent activity is limited to 32 entries in memory.
- Configuration uses only the Supervisor endpoints for this add-on's own information/options, outside the capture-state lock. Saving does not block packet processing.
- The capture descriptor blocks between packets; shutdown/hotplug is checked at most once per second while idle.
- The first controller request sends immediately. Further requests can send again after 1 second, so the usual 3.4-second search requests can retry without waiting for silence. Duplicate bursts are bounded; there are no retry timers or PC-state polls.
- Private storage contains options and, only while the receiver is modified, a small radio recovery journal.

## Logs

Use the add-on **Log** tab. Entries contain local date, time and numeric UTC offset, using the timezone supplied by Supervisor, for example:

```text
2026-12-10T21:40:00+0100 INFO XboxWake 0.3.0 starting; timezone=Europe/Madrid; autonomous mode, no MQTT
2026-12-10T21:40:01+0100 INFO Receiver ready on channel 165; 1 controller(s)
2026-12-10T21:40:15+0100 INFO Comando Xbox → gamersff: wake_sent
```

These are format examples, not measured events. `wake_sent` confirms local UDP send, not that Windows started. Logs go to stdout/stderr and the Supervisor's bounded container log handling; no additional log files or log service are created.

## Isolation and uninstall

Stop XboxWake and confirm `Stopped; no receiver recovery pending`, then uninstall through Supervisor. The temporary `xboxwake0` interface is removed and the dedicated receiver's previous link state restored. HAOS removes private app storage. No MQTT entities, topics, scripts or automations are created by this version.

If interrupted, the private journal allows the next start to restore the receiver. An abrupt kill followed by immediate uninstall can still prevent radio restoration: restart and stop normally first. Historic logs and existing backups are not erased.

**Upgrade from 0.1.0:** stop the old version while HA and MQTT are online and confirm its MQTT cleanup before updating. See the [migration procedure](xboxwake/DOCS.md).

## Development

```sh
python -m pip install PyYAML
python tools/validate.py
PYTHONPATH=xboxwake/src python -m unittest discover -s xboxwake/tests -v

docker build --target test -t xboxwake:test xboxwake
docker run --rm --network none xboxwake:test
docker build --target production -t xboxwake:0.3.0 xboxwake
```

Tests do not access production HA or send real Wake-on-LAN packets. For a simulated local UI, run `python tools/preview.py`; browser smoke tests use `python tools/ui_test.py` after installing Playwright and its Chromium browser. The preview is explicitly in-memory and cannot transmit WOL. CI builds amd64 and aarch64. The add-on is source-built by Supervisor.

**Experimental:** the user confirmed immediate sleep wake with 0.2.1. Version 0.3.0 preserves that send policy; its guided discovery has offline and browser tests. Physical discovery, production ingress and resource measurements for 0.3.0 still require testing on the target receiver. Discovery uses the configured channel only; it does not identify a device cryptographically or change pairing. See [validation](docs/VALIDATION-0.3.0.md).

Independent community project; not affiliated with Microsoft.
