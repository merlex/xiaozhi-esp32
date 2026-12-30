# WHA103: local server and battery controlled sleep

Custom ESP32-C3 profile for `YYLX-C3-AI-EJ-V102025-10-10` / WHA103.
Reported board type and build name: `wha103-local`, separate from upstream Xmini-C3.

Based on upstream commit `47d7d9288629a87c5bcd15aa3bce73eff5d612a3`.
Audio, OLED and button wiring and amplifier enable behavior are preserved from the
Xmini-C3 image already tested on the user's device. GPIO2 is no longer driven as
an addressable LED: it is reserved for ADC1 channel 2. No eFuse is written.
The external reference reports a different amplifier enable polarity; that
unrelated change is deliberately not included in this battery update.

## Measurement and display

The ADC pin assignment and stock conversion table come from the separate
[Push-to-AI WHA103 port](https://git.teralink.net/self/push-to-AI/src/branch/master/main/boards/push-to-ai-wha103/README.md)
and its `hardware/wha103.json`. The reference identifies the same PCB marking,
but it is reverse-engineered evidence from another unit, not a manufacturer's schematic.

ADC1 channel 2 / GPIO2 is sampled at 12-bit resolution and 12 dB attenuation.
Each reading averages 16 successful samples, then averages three readings.
The first readings are one second apart; subsequent readings are five seconds apart.

| Raw ADC | Estimated percentage |
| --- | --- |
| 2450 | 0 |
| 2556 | 20 |
| 2662 | 40 |
| 2768 | 60 |
| 2874 | 80 |
| 3080 | 100 |

The OLED shows the existing battery icon and an estimate such as `~85%`.
During startup or after a failed/rail ADC reading it shows `--%` and clears
the old icon; three valid readings are required to restore the estimate.
There is no calibrated battery-voltage display, charger detection, charging icon,
automatic power-off, or independently validated state-of-charge curve.
The battery must be connected. Check estimates against actual battery behavior
before relying on the thresholds. Normal ADC messages are logged under `Wha103LocalBoard`.

## Sleep policy

- At an estimated charge of **80% or higher**, inhibit sleep and keep wake-word listening active.
- At **60% or lower**, permit the normal idle timer (five minutes by default).
- Between the thresholds, retain the previous policy while this boot remains running.
- A rising estimate wakes an already sleeping board on the next timer tick.
- A falling estimate starts a fresh idle countdown.
- On startup in the middle range, or after sensor failure, sleep is permitted.

Sampling occurs on a low-priority 3072-byte task. A timer callback only reads a
cached atomic flag: it performs no ADC conversion, logging or NVS writes.
The shared timer owns all transitions caused by the battery policy.
Other boards do not register this callback and keep their original behavior.

The existing Wi-Fi portal settings remain in force. `Sleep mode = off`
overrides the low-battery timer and leaves the device awake. Leave the sleep
timers blank for the five-minute board default. An explicit timer value overrides it;
zero disables that timer. No deep-sleep shutdown is configured for this board.

## Build

```sh
python scripts/build.py wha103-local --name wha103-local \
  --language ru-RU --wake-word wn9s_hiesp \
  --build-options-json '{"wifi_provisioning":"hotspot"}' --zip
```

Default OTA URL: `http://192.168.31.229:8003/xiaozhi/ota/`.
An existing saved custom OTA URL still takes precedence.
Flash size and partition layout remain `16 MB` and `partitions/v2/16m_c3.csv`.
Successful host tests and compilation do not validate ADC calibration, physical
OLED layout, runtime SRAM, or sleep/wake on this particular unit.
