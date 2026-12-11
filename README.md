# Life Logging Desk Companion

**English** | [한국어](docs/ko/README.md) | [Русский](docs/ru/README.md) | [Қазақша](docs/kk/README.md)

A desk companion that keeps you company while you work alone: a webcam on a 2-axis gimbal follows your face, reacts to hand gestures, notices how you are doing (smiles, drowsiness, long sitting) and keeps a gentle diary of your day — shown on an ivory web dashboard and sent to Telegram (product design project prototype).

- The PC detects faces and hands in the webcam image and sends target angles to a Raspberry Pi Pico over USB serial
- The Pico moves two SG90 servos (Pan = left/right, Tilt = up/down) smoothly
- The PC also logs presence and expressions, and turns them into a daily record ("오늘은 3번 웃었고, 2시간 10분 일했어요.")

**Documents, in reading order** (enough for a person or an AI assistant to understand and run the whole project):

| Document | What it answers |
|---|---|
| README.md (this file) | What it is, what it does, how to start |
| [AGENTS.md](AGENTS.md) | Rules for anyone changing the code (hardware safety, settings that must stay in sync) and "user says X → change Y" |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How the parts fit: processes, threads, data flow, modes, life log, web API |
| [docs/SETUP.md](docs/SETUP.md) | Parts, wiring (pins), MicroPython, install on macOS / Windows / Linux |
| [docs/DEMO_VIDEO.md](docs/DEMO_VIDEO.md) | Storyline for the 1-minute introduction video |

| Situation | Reaction |
|---|---|
| A face is visible | Follows it, keeping the face in the center of the frame |
| ✋ Open palm waved left and right | Turns its head in a circle twice → returns to where it was |
| ✌️ V sign held for 0.6 s | Nods twice → returns to where it was |
| Face lost for more than 2 s | Looks around in place → resumes following once a face is found |
| Face leaves past the edge of the frame | Keeps turning that way by one field of view, then looks around there |
| You smile / doze / yawn often / sit too long | Logs it; sends a Telegram message (smile photo, rest reminder) |
| End of the day | Dashboard and `/today` show a summary and a message chosen from the day's condition |

Tracking leaves the gimbal still while the face stays in the central zone (`DEADZONE_FRAC`), so small head movements and jitter in the face box do not move it. Faces narrower than `FACE_MIN_PX` (distant people, objects) are ignored. If the face disappears past the edge of the frame (`EXIT_FRAC`), the gimbal first turns further that way (`EXIT_FOLLOW_FOV` of the field of view) and looks around from there. While the camera or the Pico is disconnected, tracking pauses and reconnects automatically.

### Situation awareness and Telegram (optional)

- `pc/situation.py` tracks presence (arrive / leave), sitting time and simple expressions (smile, drowsy, yawns) from MediaPipe FaceMesh, and writes a daily log to `pc/lifelog/` (not committed: personal data)
- `pc/diary.py` turns the log into a daily record (time at the desk, smiles, sessions, photos). Totals are recomputed from the log, so they survive restarts
- The dashboard at http://localhost:5001 (`pc/web/index.html`) shows a message chosen from the day's condition (many smiles, tired, long sitting without a break, late night … thresholds `NOTE_*` in `pc/config.py`), the live view, a one-line summary of the day ("오늘은 3번 웃었고, 2시간 10분 일했어요."), a timeline, a month calendar, the smile photos and the day's events. JSON: `/api/now`, `/api/day/<YYYY-MM-DD>`, `/api/month/<y>/<m>`. Anyone on the same network can open it, photos included
- `pc/telegram_bot.py` sends these events to a Telegram chat and answers `/status`, `/photo`, `/today` (summary + today's latest smile photo), `/yesterday`. Put the bot token in `pc/telegram_token.txt` (or `TELEGRAM_TOKEN`); the first chat that sends `/start` becomes the owner. Both files are git-ignored. Without a token the bot is simply off
- Expression thresholds are still being calibrated

> Coding agents: read [AGENTS.md](AGENTS.md) first.

## Quick start

Run every command from the **repository root**. First time: steps 0–4 in order. After that: step 4 only.

**0. Get the code**

```bash
git clone https://github.com/prectal123/Desktop_Companion_DS2.git
cd Desktop_Companion_DS2
```

The Telegram token and chat (`pc/telegram_token.txt`, `pc/telegram_chat.txt`) are not in git: copy them from the old PC if you want the bot.

**1. Install** (macOS / Linux. Windows: see [docs/SETUP.md](docs/SETUP.md#windows))

```bash
./setup.sh
```

**2. Check** — verifies packages, settings, camera and Pico connection, printing `[OK]/[WARN]/[FAIL]`

```bash
.venv/bin/python pc/tools/check_setup.py
```

**3. Upload the Pico firmware** — first time, or after changing `pico/main.py`. The Pico needs MicroPython ([how to install](docs/SETUP.md#2-install-micropython-on-the-pico-once))

```bash
.venv/bin/python pc/tools/upload_pico.py
```

**4. Run**

```bash
.venv/bin/python pc/app.py
```

- Dashboard (live view + daily record): http://localhost:5001 (from another device on the same Wi‑Fi: `http://<this PC's IP>:5001`)
- Status JSON: http://localhost:5001/status
- Stop: `Ctrl+C`

To test recognition only, with the built-in camera instead of the webcam: `PREFER_CAM=FaceTime .venv/bin/python pc/app.py`
(the built-in camera is not on the gimbal, so Pan/Tilt running to their limits is expected)

## What you need to install

| Where | What | How |
|---|---|---|
| PC | Python 3.9–3.12 (3.11 recommended) | macOS: `brew install python@3.11`, Windows: python.org |
| PC | Python packages (`pc/requirements.txt`) | `./setup.sh` installs them into `.venv` inside the repository |
| Pico | MicroPython | Copy a `.uf2` file ([docs/SETUP.md](docs/SETUP.md#2-install-micropython-on-the-pico-once)) |
| Pico | Firmware `pico/main.py` | `pc/tools/upload_pico.py` |
| macOS | Camera permission for your terminal app | Allow it in the prompt on first run |

No separate program such as Thonny is needed. Uploading to the Pico uses `mpremote` (included in the packages).

## How the environment and connections are handled

### Library versions

The versions in `pc/requirements.txt` are **pinned** to a combination that has been tested. Do not upgrade them casually.

| Package | Used for | What to watch out for |
|---|---|---|
| `mediapipe==0.10.21` | Hand recognition (`mp.solutions.hands`) | Supports **Python 3.9–3.12 only** — this is why the Python version is limited. Uses the legacy `mp.solutions` API, so other versions may behave differently |
| `numpy==1.26.4` | Frame arrays | mediapipe 0.10.21 requires `numpy<2`. With numpy 2.x, mediapipe breaks at import time |
| `opencv-contrib-python==4.10.0.84` | Opening the camera, face detection (`FaceDetectorYN` + `yunet.onnx`), drawing | mediapipe requires `opencv-contrib-python`, so only that one is pinned. Unpinned, the latest release gets installed; if `opencv-python` is also installed, there are two copies of `cv2` and it is unclear which one is used → **do not install `opencv-python` separately** |
| `Flask` | Live view web server | — |
| `pyserial` | USB serial to the Pico, finding the Pico port | — |
| `mpremote` | Uploading firmware to the Pico | Fails if Thonny is holding the Pico port |

- Packages go into a **virtual environment `.venv` inside the repository**, not the system Python, so they don't mix with other projects' package versions
- The face detection model `pc/yunet.onnx` is included in the repository; no separate download (228 KB, MIT License)

### Telling the webcam apart from the built-in camera

A laptop has a built-in camera, but the one on the gimbal is the USB webcam. **If the gimbal is driven from the built-in camera's image, the face never reaches the center no matter how far it turns, so it runs to its limit** → only the webcam may be used.

- Problem: OpenCV opens cameras by **number only (0, 1, …)**, not by name. The numbers change with plug order and USB state
- What is done on macOS (`pc/camera_worker.py`)
  1. Get the camera **names** and unique IDs from `system_profiler SPCameraDataType -json`
  2. OpenCV (AVFoundation) numbers cameras in **unique-ID string order**, so sorting the list by unique ID gives the number → name mapping
  3. Open the number of the camera whose name contains `WEBCAM` (setting `PREFER_CAM`)
  4. If there is no webcam, **do not fall back to the built-in camera**; retry every 0.5 s until the webcam reappears. The gimbal stays still meanwhile
- Windows/Linux: camera names are obtained differently, so selection is not by name. Camera 0 is used; if the webcam has another number, set it directly, e.g. `CAM_INDEX=1`
- To test with another camera: `PREFER_CAM=FaceTime` (part of the name) or `CAM_INDEX=<number>`

### When the webcam disconnects and reconnects

- With a loose webcam USB connection (e.g. the cable shaking as the gimbal moves), it drops and comes back frequently
- macOS does not refresh the camera list inside a process that is already running, so **the same process cannot open the re-plugged webcam**. `cap.read()` can even hang forever
- So the camera is read by a **separate child process (`camera_worker.py`)**, and the main program kills and restarts that process when no frame arrives for 0.5 s → recovers automatically within a few seconds after re-plugging

### Identifying the Pico port

- The Pico shows up as a USB serial port (macOS `/dev/cu.usbmodemXXXX`, Windows `COMx`)
- But **this webcam also creates a serial port** (same `usbmodem` name). Choosing by name could send commands to the webcam's port
- So the Pico is found by its **USB vendor ID (VID `0x2E8A` = Raspberry Pi)**, not by port name (`pc/devices.py`). To set it manually: `PICO_PORT`
- A serial port can be used by only one program at a time. Uploading firmware or using Thonny while `app.py` is running will fail

## Documents

| Document | Contents |
|---|---|
| [docs/SETUP.md](docs/SETUP.md) | Parts, wiring, MicroPython install, per-OS setup, troubleshooting |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Code structure, data flow, serial protocol, mode switching, delay compensation |
| [AGENTS.md](AGENTS.md) | Working rules and verification steps for coding agents |

Translations of this README and SETUP: [한국어](docs/ko/) · [Русский](docs/ru/) · [Қазақша](docs/kk/). If a translation and the English differ, the English is correct.

## Files

```
setup.sh              Creates the virtual environment (.venv) + installs packages
pc/
  app.py              Entry point: starts threads + web server (/, /video, /status, /snap, /api/*, /photo/*)
  config.py           Every tunable value (directions, speed, motion size, ports …)
  vision.py           Camera loop: face and hand recognition, gesture detection, on-screen display
  control.py          Control loop: mode switching (track / animate / search), delay compensation, sending to Pico
  behaviors.py        Gesture rules + motion shapes (circle, nod, look around)
  devices.py          Camera and Pico connections (auto-reconnect)
  camera_worker.py    Child process dedicated to the camera
  state.py            Values shared between threads
  situation.py        Presence, sitting time, expressions → events + daily log
  diary.py            Daily record from the log: time at the desk, smiles, timeline, photos, calendar
  telegram_bot.py     Telegram notifications and commands
  web/index.html      Dashboard page (ivory, minimal): live view + daily record
  yunet.onnx          Face detection model (OpenCV Zoo YuNet, MIT License)
  tools/
    check_setup.py    Environment and connection check
    upload_pico.py    Pico firmware upload
    cam_check.py      Checks that the webcam actually delivers frames (4 s)
    move_cam_test.py  Moves the gimbal through 14 poses and reports frame drops per pose (finds cable problems)
    measure_fov.py    Measures the camera's effective HFOV/VFOV by turning the gimbal ±8°
pico/
  main.py             Pico firmware (MicroPython)
```

Code comments and terminal messages are in Korean.
