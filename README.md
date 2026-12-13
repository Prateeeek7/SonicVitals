# SonicVitals

ESP32-S3 node (GC2145 camera + INMP441 chest microphone + SSD1306 OLED) streaming to a
Python host that estimates heart rate (camera rPPG + acoustic PCG, fused), respiration
rate and RMSSD, with a browser workstation. Research prototype — not a medical device.

## 1. Flash the node
Pick the build that matches the board:

| Board | Build | Data link | Mic |
|---|---|---|---|
| Single USB-C (CH340 bridge), e.g. this prototype | `esp32s3_wifi` (default) | Wi-Fi, TCP port 3333 | yes |
| Has a native USB connector | `esp32s3` | native USB-CDC | yes |
| Single USB-C, no Wi-Fi wanted | `esp32s3_uart` | UART 1 Mbaud | no (pin conflict) |

```
cd Firmware
pio run -t upload                      # esp32s3_wifi over /dev/cu.usbserial-110
```
Stop the host server (or run it with `SONICVITALS_LINK=wifi`) while flashing: a server probing the
serial port can reset the chip in the middle of an upload ("The chip stopped responding").
Wi-Fi: copy `wifi_secrets.example.h` to `wifi_secrets.h` and fill in your 2.4 GHz network to join it
(the host finds the node as `sonicvitals.local`). Without that file the node starts its own WPA2 hotspot
(name and password in `wifi_secrets.example.h`); join it from the laptop and the host finds the node at
192.168.4.1. The OLED bottom line shows `IP ...` or `AP ...` until the host connects.

## 2. Run host + UI
```
./start_all.sh                              # backend :5001 + dashboard http://localhost:3001, finds the node over Wi-Fi
./start_all.sh --webcam                     # use the laptop webcam as the camera (node mic still used if online)
./start_all.sh --no-browser --node-wait 60  # do not open the browser; look for the node for up to 60 s
```
`start_all.sh` checks the Python packages and the Wi-Fi band (the node needs 2.4 GHz), scans the Mac's subnet
for the node on TCP 3333, starts both servers, waits until they answer and prints the node, camera and
microphone status. Ctrl+C stops everything. Logs: `data/server.log`, `data/frontend.log`. `start.sh` just calls `start_all.sh`.
Check the **Device Management** tab: measured frame rate must be >= 5 fps (ideally 10-15),
frames rejected < 1 %, audio blocks lost < 1 %, video source = ESP32-S3.

## 3. Record a session
Experiments tab -> participant ID, condition (C1-C5), notes -> Start. Raw data goes to
`data/sessions/<timestamp>_<participant>/` (frames.csv, audio.wav, audio_blocks.csv,
estimates.csv, meta.json). Add the reference data to the same folder:
- `reference.csv`: `host_time` (Unix s, same computer clock) + `hr_ref`, `rr_ref`, `spo2_ref`
- `rpeaks.csv` (optional): `host_time` of each ECG R peak, for reference RMSSD

## 4. Evaluate (fills paper Tables VI-VIII)
```
python3 analysis/evaluate.py data/sessions/* --out analysis/results --dev-participants P01,P02 --write-calibration
```
Development participants are used only for thresholds and the SpO2 calibration and are
excluded from all reported metrics. Output: `tables.tex`, CSVs, `bland_altman.pdf`.

## Tests
```
python3 -m pytest backend/tests -q
```
The unit tests use synthetic signals to check the DSP; the running system only ever shows
data measured by the node.

## Benchmark
`benchmark/` runs SonicVitals and reference rPPG methods on UBFC-rPPG (see `benchmark/README.md`).
Results of the current code are in `benchmark/results_2026-12-13/`.
`analysis/hardware_eval.py` measures the prototype's stream timing and exposure control from a recorded session.

## Repository layout
| Path | Contents |
|---|---|
| `Firmware/` | ESP32-S3 node firmware (PlatformIO) |
| `backend/` | Host server: rPPG, acoustic PCG, quality gate, display stabiliser, recorder, tests |
| `Frontend/` | Browser dashboard |
| `scripts/` | Static file server for the dashboard |
| `analysis/` | Session evaluation, reference conversion, hardware evaluation |
| `benchmark/` | UBFC-rPPG benchmark code, Colab notebook and results |
| `Report/` | Final project report, final presentation and WOPI poster |

Recorded sessions (`data/sessions/`) are not published.
