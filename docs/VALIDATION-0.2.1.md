# XboxWake 0.2.1 · validation

The sliding silence gate in 0.2.0 updated last_seen on every Probe Request. A continuous 3.4-second search stream therefore produced one WOL only, and a quick off/on could remain suppressed even after the PC had been asleep for more than 20 seconds. This is a confirmed application behavior defect relative to prompt repeated wake attempts.

0.2.1 timestamps accepted sends instead of every received frame. The first request is immediate; later requests can send after one second by default. Suppressed duplicate bursts cannot extend the window. No retry timer or new worker is added.

Regression cases use the observed 3.4-second spacing, sub-second duplicate bursts, fast restart at 5 seconds, continuous traffic bounds and legacy configuration migration.

Separate unresolved observation: several WOL packets were captured leaving Ethernet with the correct GamerSFF Magic Packet payload but did not wake the PC. Fixing the silence gate is not proof that all intermittent wake failures are resolved. No network device or Windows setting was changed. Physical acceptance of quick post-sleep wake remains pending.

Local checks: YAML/options/translations validated; 22 tests passed in the Linux container with networking disabled. Includes real libpcap offline BPF filtering and the autonomous runtime test.
