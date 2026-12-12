# Setup and connection guide

**English** | [한국어](ko/SETUP.md) | [Русский](ru/SETUP.md) | [Қазақша](kk/SETUP.md)

## 0. Parts

| Part | Notes |
|---|---|
| Raspberry Pi Pico (Pico W, Pico 2, Pico 2 W also work) | Runs MicroPython. A W model can also take commands over Wi-Fi (section 2b) |
| 2 × SG90 180° servo | One for left/right (Pan), one for up/down (Tilt) |
| USB webcam | Mounted on the gimbal. On macOS the camera whose name contains `WEBCAM` is picked automatically (if yours differs, see `PREFER_CAM`/`CAM_INDEX` below) |
| External 5 V supply (recommended) | For the servos. About 5 V 2 A |
| 2 USB cables, jumper wires | The Pico cable must support **data**, not charging only |
| PC | Developed and tested on macOS. Windows/Linux should work but are untested |

## 1. Wiring

```
 Servo wire          Connect to
 ────────────────    ──────────────────────────────────────────
 Pan  orange (signal) → Pico GP14  (pin 19)
 Tilt orange (signal) → Pico GP15  (pin 20)
 Both servos red (+)  → external 5V (+)      * without an external supply: Pico VBUS (pin 40)
 Both servos brown (−)→ external 5V (−)  ──┐
 Pico GND (pin 38, etc.) ──────────────────┘ * GND must be connected together (common ground)
```

- **Do not power the servos from the 3V3 pin** (not enough torque, the Pico resets)
- Running the servos from VBUS (USB 5 V) can starve the Pico of current during fast moves, so it freezes or drops off USB → use an external 5 V supply for demos
- Pin numbers: with the Pico's USB connector at the top, top-left is pin 1 and top-right is pin 40
- Angle reference: servo 90° = straight ahead. When assembling, send the servos to 90° (right after `upload_pico.py`, or with `check_setup.py --move`) and attach the horns pointing straight ahead. If "straight ahead" is off, the gimbal soon hits a limit on one side (Pan 20–160°, Tilt 30–150°)

## 2. Install MicroPython on the Pico (once)

1. Download the latest `.uf2` for your board: https://micropython.org/download/RPI_PICO/ (Pico W: `RPI_PICO_W`, Pico 2: `RPI_PICO2`, Pico 2 W: `RPI_PICO2_W`). The boot drive shows `RPI-RP2` (Pico 1) or `RP2350` (Pico 2)
2. **Hold the Pico's BOOTSEL button** while plugging USB into the PC → a drive called `RPI-RP2` appears
3. Drag the `.uf2` file onto that drive; the Pico restarts automatically and the install is done
4. Check: `.venv/bin/python -m mpremote devs` should list a line containing `2e8a`

## 2b. Wi-Fi control (optional, Pico W / Pico 2 W)

The PC can send gimbal commands over Wi-Fi (UDP port 4210) instead of USB. The webcam still needs its USB cable to the PC.

1. Put the PC and the Pico on the same **2.4 GHz** network. Campus / enterprise Wi-Fi (ID + password login) usually does not work: use a phone hotspot (the PC keeps internet, so Telegram still works)
2. With the Pico on USB, run and type the network name and password when asked (stored only on the Pico as `/wifi.json`, not on the PC or in git):
   ```bash
   .venv/bin/python pc/tools/upload_pico.py --wifi
   ```
   It ends with `[OK] 와이파이로 Pico 응답: <IP>` when the Pico answers over Wi-Fi
3. Unplug the Pico's USB and power it from 5 V (VSYS pin 39 or a USB power bank). Start `app.py` as usual: with no Pico on USB it finds the Pico on the network (`PICO_LINK=auto`)
4. To go back to USB only: `upload_pico.py --wifi-off`

## 3. PC environment

### macOS / Linux

```bash
./setup.sh                                     # create .venv + install pc/requirements.txt
.venv/bin/python pc/tools/check_setup.py       # check
.venv/bin/python pc/tools/upload_pico.py       # upload firmware (with the Pico connected)
.venv/bin/python pc/app.py                     # run
```

- Requires Python 3.9–3.12 (mediapipe limitation). 3.11 recommended. If missing, on macOS: `brew install python@3.11`
- **macOS camera permission**: on first run, a prompt asks to allow camera access for your terminal app (Terminal, iTerm, VS Code, …). If you missed it, enable that app under System Settings → Privacy & Security → Camera, then restart the app
- Linux: if you lack serial port permission, run `sudo usermod -aG dialout $USER` and log in again

### Windows

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r pc\requirements.txt
.venv\Scripts\python pc\tools\check_setup.py
.venv\Scripts\python pc\tools\upload_pico.py
.venv\Scripts\python pc\app.py
```

- On Windows the camera is not chosen by name; camera 0 is used. If the laptop's built-in camera is 0, set the webcam's number first: `$env:CAM_INDEX=1`

## 4. Environment variables (optional)

| Variable | Default | Purpose |
|---|---|---|
| `PREFER_CAM` | `WEBCAM` | (macOS) Only use a camera whose name contains this string. E.g. `PREFER_CAM=FaceTime` |
| `CAM_INDEX` | none | Select the camera by number instead of name (all OSes). E.g. `CAM_INDEX=1` |
| `PICO_PORT` | auto (VID 0x2E8A) | Set the Pico port directly. E.g. `/dev/cu.usbmodem1401`, `COM5` |
| `PICO_LINK` | `auto` | `usb`, `wifi` or `auto` (USB if plugged in, otherwise Wi-Fi) |
| `PICO_HOST` | none (broadcast) | Pico IP over Wi-Fi, if broadcast discovery is blocked on your network. E.g. `172.20.10.3` |
| `PORT` | `5001` | Web server port |

To see camera names on macOS: `system_profiler SPCameraDataType`

## 5. Step-by-step check

1. `check_setup.py` reports all `[OK]`
2. `check_setup.py --move` → the servos go straight ahead → left/right → up/down by 10°
3. Run `app.py`, open http://localhost:5001: a green box on your face, `Mode: TRACK` at the top right
4. Move your face to one side of the frame: the gimbal follows and brings the face back to the center
   - If it moves away instead, flip the sign of `PAN_DIR` (left/right) or `TILT_DIR` (up/down) in `pc/config.py`
5. Wave an open palm → `Mode: ANIM` + circle / V sign → nod / cover your face → `Mode: SEARCH` after 2 s

## 6. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `[FAIL]` camera open failed — no camera permission | See macOS camera permission in section 3 |
| `[FAIL]` no camera whose name contains 'WEBCAM' | Check the webcam connection. If its name differs, set `PREFER_CAM` to part of the name |
| Live view keeps freezing, `카메라 끊김` (camera lost) repeats in the terminal | Loose webcam USB connection. Secure the cable so it doesn't shake when the gimbal moves; plug into the PC directly instead of a hub. Recovers automatically when it reconnects |
| Pico port not found | Check the cable carries data and MicroPython is installed (section 2) |
| `Resource busy` / `failed to access` | Another program (app.py, Thonny, another terminal) is using the Pico port → close it |
| `could not enter raw repl` | Unplug and re-plug the Pico, then retry |
| Gimbal suddenly stops moving (status still `connected`) | The Pico froze from servo current. Stop `app.py` → re-plug the Pico → run again. If frequent, use an external 5 V supply |
| Goes all the way to one side and stays there | Direction sign (`PAN_DIR`/`TILT_DIR`) is reversed, or the horn isn't attached straight ahead (section 1) |
| Motion is choppy | If it is choppy even with smooth commands, it's mechanical (turntable friction, misaligned axis, off-center weight, damaged servo gears) |
| Overshoots and wobbles | Set `TRACK_K` in `pc/config.py` to 0.6 |
