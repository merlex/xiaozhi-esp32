# WHA103: battery display and battery controlled sleep

Custom ESP32-C3 profile for `YYLX-C3-AI-EJ-V102025-10-10` / WHA103.
Reported board type and build name: `wha103-local`, separate from upstream Xmini-C3.

The initial device-tested port was based on upstream 2.7.0 commit
`47d7d9288629a87c5bcd15aa3bce73eff5d612a3`. This profile ports those board
changes onto upstream 2.8.0 (`67be9b7` before the board changes).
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

## Hi ESP interruption during radio and speech

This profile enables `CONFIG_WAKE_WORD_DETECTION_IN_SPEAKING=y` for standalone
WakeNet. Build with `--wake-word wn9s_hiesp` as shown below. While the server sends
radio or TTS, the device runs the local detector with microphone uplink disabled.
Say **Hi ESP**, wait for the popup/listening indication, then say **stop the radio**
(or another command in the server's language). The wake event itself aborts radio;
the following command is recognized after playback stops. Saying only "stop"
over radio is not supported by this mode.

The firmware gates incoming audio, sends the existing `abort` message and drops
queued playback before listening. This works with the same control protocol on
WebSocket and MQTT. It affects all server `tts` playback, not only radio, because
the firmware receives radio through that existing audio path. HTTP `notify`
playback is outside this option.

For xiaozhi-go, explicit abort must cancel the radio turn. `chat.barge_in: none`
can remain in use: the wake event aborts before the command arrives. Setting
`barge_in: asr` alone does not enable listening during playback on this board.
This mode does not provide AEC; reduce playback volume if Hi ESP is masked by
the speaker. Runtime memory, recognition and interruption latency need validation
on the actual WHA103; host tests and a build cannot verify acoustic behavior.

Hardware checklist after flashing:

1. Start radio; verify playback remains stable with the local detector enabled.
2. Say Hi ESP; check `Wake word detected` in Speaking, `Abort speaking`, a server
   abort, and Listening/popup without draining the old radio backlog.
3. Say the command after the popup; verify one new recognized request and reply.
4. Repeat with TTS, reconnect and several volumes; check free/minimum heap and
   false triggers. In sleep, the existing charge-based sleep policy still applies.

## Build

```sh
python scripts/build.py wha103-local --name wha103-local \
  --language ru-RU --wake-word wn9s_hiesp \
  --build-options-json '{"wifi_provisioning":"hotspot"}' --zip
```

This profile uses the project's default OTA URL and does not embed a private
server address. To use a custom server, set its OTA URL in the device's Wi-Fi
configuration portal. An existing saved custom OTA URL still takes precedence.
Flash size and partition layout remain `16 MB` and `partitions/v2/16m_c3.csv`.
Upstream 2.8.0 defaults this board's generated assets to BundleFS v3. Its
partition boundaries remain unchanged, but do not assume the generated assets
are interchangeable with the older 2.7.0 application. Keep application and assets
versions matched; the 2.8.0 boot smoke test is recorded below.

## Verification and provenance

The 2.7.0 version was installed on the user's ESP32-C3 revision 0.4 on
2026-12-30, preserving NVS and Wi-Fi. USB logs confirmed codec and OLED driver
initialization, local OTA connection, the Hi ESP model and audio input enabled.
Two readings averaged raw ADC 2895 and 2897 (16 samples each), both estimating
82% and setting `keep_awake=1`. The user confirmed the battery was connected.
This validates battery sampling and high-charge policy selection; it does not
calibrate the percentage, visually verify the new text layout, or exercise the
physical discharge-to-60% transition.

The installed 2.7.0 application SHA-256 is
`25894347e7ab319fefbf904011ee85bba4283750ac1cfcf3df64d387f6d10463`.
The full image SHA-256 is
`5c9ea1ae232c489ca811f6f175dabeef406c5fd63736073f52436a5413096c1b`.
Its SDK image was
`espressif/idf@sha256:fa1b85b314e104e8b27db06c51ba232fce83146118b7c22858fb71d668d66d39`
(ESP-IDF `v6.1.1-990-gf055aa2808c`).

Tests run the production conversion/smoothing policy against the stock table,
original boot samples, a charge/discharge cycle, and sensor failures. The shared
idle-timer test exercises inhibition, waking a sleeping detector, and starting a
fresh countdown after inhibition ends. Run them with:

```sh
python3 -m unittest scripts.tests.test_power_save_timer scripts.tests.test_wha103_battery -v
```

## 2.8.0 hardware smoke test

On 2026-12-30 the 2.8.0 application and its matching BundleFS v3 resources
were installed on the same ESP32-C3 revision 0.4. The partition table matched the previous firmware. A full 16 MiB backup
was saved before separate partition writes, preserving NVS and Wi-Fi.

A 70-second USB capture confirmed:

- Firmware reports version 2.8.0 and enters idle after local OTA configuration.
- BundleFS mounts generation 1, two files, seven of 61 64 KiB data blocks used.
- `wn9s_hiesp` initializes and the codec input is enabled.
- Three battery estimates are 81% at raw ADC 2892, 2889 and 2890, each from
  16 samples; `keep_awake=1` is selected.
- The last free SRAM reading is 71,984 bytes, with a 52,532-byte minimum watermark.
- No error-level startup message or panic was captured.

This is a boot/sampling smoke test, not a confirmed voice conversation, a visual
OLED-layout check, voltage calibration, or a physical discharge-to-60% test.
Those checks remain pending. The smoke-tested build used a custom OTA endpoint;
the PR profile inherits the upstream default. The wake-during-playback change
documented above was added later and is not covered by this older hardware smoke
test. Its acoustic behavior still requires the separate checklist above.

Full Flash backups, NVS dumps, serial logs with device identity and generated
firmware are intentionally kept outside Git; they may contain private settings.

## Wake-interruption validation (2026-12-30)

- 227 host tests ran successfully; five were skipped for unavailable host dependencies.
- The TTS callback test compiles both opt-in states, preserves AFE/realtime
  behavior, and verifies that standalone wake detection runs without voice uplink.
- The wake-event test executes the application methods against a queued-playback
  mock: abort gates late audio and resets playback before entering Listening.
- The xiaozhi-go integration test confirms radio cancellation by
  `abort(reason=wake_word_detected)` and a new command/reply with `barge_in: none`;
  its complete fresh race-test suite passes. It simulates an already recognized
  command and does not validate real ASR/acoustics.
- The WHA103 ESP-IDF 6.1 build succeeds with the option enabled, `wn9s_hiesp`,
  16 MB Flash and matching BundleFS v3 resources; the app fits its partition.
- A separate Xmini-C3 control build succeeds with the same SDK/model and
  `CONFIG_WAKE_WORD_DETECTION_IN_SPEAKING` unset, checking the default-off path.

The build was flashed and booted with the selected model and microphone input
enabled. Idle Hi ESP activation was observed in the USB log. The user reported
that activation during radio failed, including at reduced volume; button-driven
interruption worked. The radio capture contained no wake-detection event before
the button interruption, so reliable acoustic interruption is not yet validated.
The hardware checklist above remains required, including heap and playback stability.

For diagnosis, `CONFIG_WAKE_WORD_PLAYBACK_DIAGNOSTICS=y` logs detector enable
changes and five-second microphone sample counts/aggregate levels. It logs no
audio samples, is disabled by default, and is not enabled in the public profile.
