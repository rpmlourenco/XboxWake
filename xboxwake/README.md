# XboxWake

Turn on an Xbox Wireless controller to wake your gaming PC. A dedicated USB receiver listens passively and preserves the existing pairing.

- Modern web interface inside Home Assistant, with guided automatic controller discovery.
- Add computers, name controllers and manage associations without YAML. Web changes apply without restarting.
- Controller requests send Wake-on-LAN immediately and can retry once per second, including when the PC is already on.
- No MQTT, Core API access or external automation.
- Lightweight kernel-filtered capture; discovery is temporary and bounded.
- Logs with date, time and timezone in the add-on Log tab; recent activity in the interface.

Experimental. Requires a dedicated compatible receiver. Discovery uses the configured radio channel. Read Documentation for setup, upgrading and removal.
