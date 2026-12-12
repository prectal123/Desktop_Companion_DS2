# Life Logging Desk Companion

**English** | [한국어](docs/ko/README.md) | [Русский](docs/ru/README.md) | [Қазақша](docs/kk/README.md)

A desk companion that keeps you company while you work alone: a webcam on a 2-axis gimbal follows your face, reacts to hand gestures, notices how you are doing (smiles, drowsiness, long sitting) and keeps a gentle diary of your day — shown on an ivory web dashboard and sent to Telegram (product design project prototype).

- The PC detects faces and hands in the webcam image and sends target angles to a Raspberry Pi Pico over USB serial
- The Pico moves two SG90 servos (Pan = left/right, Tilt = up/down) smoothly. With a Pico W / 2 W the commands can also go over Wi-Fi ([setup](docs/SETUP.md#2b-wi-fi-control-optional-pico-w--pico-2-w))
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
| ✌️ V sign held for 0.6 s | Quick "shutter nod" (dips 15° and snaps back) and saves a candid photo |
| ☓ Two index fingers crossed (X), held 0.5 s | Privacy: turns to its own right with its head slightly up and stays there for `PRIVACY_SEC` (90 s); Telegram `/back` ends it early. No photos or expressions are logged meanwhile |
| You look straight at it for 3 s | Shy: turns 20° aside and down, peeks back halfway, then returns (`SHY_*`) |
| Your face is still for a while | Now and then (every 2–5 min) glances around the room (`IDLE_*`, `GLANCE_*`) |
| You talk | Small listening nods at pauses in your voice; one slow deep nod 1.5 s after you finish (`LISTEN_*`, from microphone loudness only) |
| Face lost for more than 2 s | Looks around in place → resumes following once a face is found |
| Face leaves past the edge of the frame | Keeps turning that way by one field of view, then looks around there |
| Still not found after 10 s | Droops its head and waits. Every 5–10 min (or when it hears a voice) lifts its head to check; greets you with a circle when you are back (`AWAY_*`, `DROOP_*`) |
| You smile / doze / yawn often / sit too long / lean close to the screen / slump | Logs it; Telegram reminders. Smile photos are kept quietly and sent later as a "gift" (once a day, when you leave the desk) |
| End of the day | Dashboard and `/today` show a summary and a message chosen from the day's condition |

Tracking leaves the gimbal still while the face stays in the central zone (`DEADZONE_FRAC`), so small head movements and jitter in the face box do not move it. Faces narrower than `FACE_MIN_PX` (distant people, objects) are ignored. If the face disappears past the edge of the frame (`EXIT_FRAC`), the gimbal first turns further that way (`EXIT_FOLLOW_FOV` of the field of view) and looks around from there. While the camera or the Pico is disconnected, tracking pauses and reconnects automatically.

### Situation awareness and Telegram (optional)

- `pc/situation.py` tracks presence (arrive / leave), sitting time and simple expressions (smile, drowsy, yawns) from MediaPipe FaceMesh, and writes a daily log to `pc/lifelog/` (not committed: personal data)
- `pc/diary.py` turns the log into a daily record (time at the desk, smiles, sessions, photos). Totals are recomputed from the log, so they survive restarts
- The dashboard at http://localhost:5001 (`pc/web/index.html`) shows a message chosen from the day's condition (many smiles, tired, long sitting without a break, late night … thresholds `NOTE_*` in `pc/config.py`), the live view, a one-line summary of the day ("오늘은 3번 웃었고, 2시간 10분 일했어요."), a timeline, a polaroid strip of three photos with gesture badges (waves · candids · water breaks · minutes talked), a mood calendar (dot colour = smiles vs tiredness, dot size = hours together), a "then vs now" pair (a photo from about a month earlier next to the selected day; for a demo, drop an old photo named `then_YYYYMMDD_HHMMSS.jpg` into `pc/lifelog/photos/`), the photos and the day's events. JSON: `/api/now`, `/api/day/<YYYY-MM-DD>`, `/api/month/<y>/<m>`, `/api/then/<YYYY-MM-DD>`. Anyone on the same network can open it, photos included
- `pc/audio.py` listens to the microphone (the webcam's, by name `PREFER_MIC`; else the default one) for loudness only — speaking / pause / finished — to drive the listening nods. It records only in `/talk` mode (`pc/lifelog/talks/talk_*.wav` + `.mp4` video), and after `/done` transcribes the recording locally with faster-whisper (`talk_*.txt`, `TALK_MODEL`, `TALK_LANG`). Nothing leaves the computer
- `pc/telegram_bot.py` sends these events to a Telegram chat and answers commands: `/talk` … `/done` (listener mode: records, nods along, mutes notifications), `/peek` (looks right and left and sends both views), `/breathe` (breathing along with slow head lifts), `/water` (logs a water break, spins once), `/later <task>` (reminds you the next morning), `/memory` (a photo from more than a week ago), `/privacy` · `/back`, `/today`, `/yesterday`, `/status`, `/photo`. It also sends a "still keeping your desk warm" message after `MISS_HOURS` without seeing you. Put the bot token in `pc/telegram_token.txt` (or `TELEGRAM_TOKEN`); the first chat that sends `/start` becomes the owner. Both files are git-ignored. Without a token the bot is simply off
- Expression thresholds are still being calibrated

> Coding agents: read [AGENTS.md](AGENTS.md) first.

## Quick start

Run every command from the **repository root**. First time: steps 0–4 in order. After that: step 4 only.

**0. Get the code**

```bash
git clone https://github.com/prectal123/Desktop_Companion_DS2.git
cd Desktop_Companion_DS2
```

The Telegram token and chat (`pc/telegram_token.txt`, `pc/telegram_chat.txt`) and the life log (`pc/lifelog/`) are not in git: copy them from the old PC if you want them. Full checklist: [Moving to another computer](#moving-to-another-computer).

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

## Moving to another computer

This section is a checklist for whoever sets the project up on a new PC: a person, or an AI coding assistant working on that PC. Follow the steps in order. Each step says how to check that it worked. Where a step needs a human (unplugging hardware, typing a password, clicking a permission prompt), it says so. An assistant should stop there and ask.

### What moves and what doesn't

| Item | In git? | How it gets to the new PC |
|---|---|---|
| Code, docs, face model `pc/yunet.onnx`, web page | Yes | `git clone` (step 1). Only what has been **committed and pushed** is in the clone. Before leaving the old PC, check `git status` there: anything listed as modified or untracked exists only on that PC |
| Python packages | No (`.venv/` is ignored) | Installed fresh by `./setup.sh` (step 2). Never copy `.venv` or another virtual environment between PCs |
| Speech-to-text model (faster-whisper `small`, ~500 MB) | No | Downloaded automatically from Hugging Face the first time a `/talk` recording is transcribed. It is stored in `~/.cache/huggingface/` |
| Pico firmware and the Pico's Wi-Fi settings | No (they live on the Pico) | Nothing to do: they stay on the Pico. Re-upload only if `pico/main.py` changed (step 5) |
| Telegram bot token `pc/telegram_token.txt` | No (secret) | Copy the file by hand (USB stick, AirDrop). Never paste it into chat, git or an issue |
| Telegram owner chat `pc/telegram_chat.txt` | No (personal) | Copy by hand. If it's missing, the first chat that sends `/start` to the bot becomes the owner |
| Life log `pc/lifelog/` (daily logs, photos, `talks/` recordings and transcripts, `later.json`) | No (personal) | Copy the whole folder by hand to keep the history and the dashboard calendar. Skip it to start a fresh diary |
| Snapshots `pc/snapshots/` | No | Optional, copy by hand |

### Step by step

**1. Get the code.** Use the folder name that `git clone` creates. All later commands run from that folder (the repository root).

```bash
git clone https://github.com/prectal123/Desktop_Companion_DS2.git
cd Desktop_Companion_DS2
```

Check: `ls` shows `README.md`, `AGENTS.md`, `setup.sh`, `pc/`, `pico/`, `docs/`. `pc/audio.py` must exist. If it doesn't, the latest work was not pushed from the old PC.

**2. Install Python and the packages.**
- Needs Python **3.9–3.12**; 3.11 is the tested version. mediapipe does not support 3.13 or newer.
  - macOS: `brew install python@3.11`
  - Windows: install 3.11 from python.org
  - Linux: use your package manager
- macOS / Linux: `./setup.sh`. Windows: the commands in [docs/SETUP.md](docs/SETUP.md#windows).
- This creates `.venv/` inside the repository and installs the pinned versions from `pc/requirements.txt`. Do not upgrade them (see [Library versions](#library-versions)).

**3. Copy the personal files** from the old PC, if wanted (table above): `pc/telegram_token.txt`, `pc/telegram_chat.txt`, `pc/lifelog/`. Put them at the same paths.

**4. Connect the hardware.**
- Webcam USB → this PC.
- Pico USB → this PC. A data cable is needed, not a charge-only one.
- The wiring is unchanged: Pan signal GP14 (pin 19), Tilt signal GP15 (pin 20); see [docs/SETUP.md](docs/SETUP.md#1-wiring).
- An assistant must tell the human before anything that moves the servos (steps 5–7).

**5. Check the setup.**

```bash
.venv/bin/python pc/tools/check_setup.py
```

- Each line starts with `[OK]`, `[WARN]` or `[FAIL]`. Fix every `[FAIL]` as the line says. Exit code 0 = everything passed.
- **macOS camera permission:** the first run asks to allow the camera for the terminal app. If it was denied, enable it under System Settings → Privacy & Security → Camera, then restart the terminal. An AI assistant's own shell often has no camera permission. In that case run `check_setup.py --no-camera` yourself, and ask the human to run camera commands in their own terminal.
- **macOS microphone permission:** the same applies to the microphone (Privacy & Security → Microphone). Without it, the listening nods and `/talk` stay silent, but everything else works.
- Only if `pico/main.py` changed since the Pico was last flashed, or `check_setup` reports a firmware `[FAIL]`: `.venv/bin/python pc/tools/upload_pico.py`. The servos move to 90° when it finishes.

**6. Choose USB or Wi-Fi for the Pico.**
- **USB (simplest):** keep the Pico plugged in. `app.py` finds it by vendor ID `0x2E8A`.
- **Wi-Fi:** the Pico remembers the network it was set up for. The new PC must join that same 2.4 GHz network (for example the same phone hotspot). Then unplug the Pico's USB and power it from 5 V, and `app.py` finds it by broadcast.
  - To switch it to a different network, plug the Pico in by USB and have **the human** run `.venv/bin/python pc/tools/upload_pico.py --wifi`. It asks for the Wi-Fi name and password. An assistant must never type or store that password.
  - If broadcast discovery is blocked, set `PICO_HOST=<Pico IP>`.

**7. Run.**

```bash
.venv/bin/python pc/app.py
```

- It is a long-running server. Run it in a terminal the human can see (camera permission, Ctrl+C to stop).
- Check with `curl -s localhost:5001/status`. Expected: `camera` = webcam name, `pico_connected: true`, `mode: "TRACK"` while a face is visible, `mic` = a microphone name. The full field list is in [AGENTS.md](AGENTS.md#verification).
- Dashboard: http://localhost:5001

**8. Telegram (optional).**
- **Only one computer may run the bot at a time.** If `app.py` is still running on the old PC, Telegram splits the messages between the two (or the new PC sees `409 Conflict`). Stop the old one first.
- With the token file in place, `telegram` in `/status` should show the bot's name (`@…`) within a minute. `(/start 대기)` after the name means no owner chat yet: send `/start` to the bot. `off (토큰 없음)` means there is no token, and `error: …` is a network problem; the bot retries on its own.

**9. Things that may differ on a new PC.**

| Difference | What to do |
|---|---|
| Windows / Linux | The camera can't be picked by name. Set `CAM_INDEX=<number>` if camera 0 isn't the webcam. The microphone is still picked by name (`PREFER_MIC`, default `WEBCAM`). Linux serial permission: `sudo usermod -aG dialout $USER` |
| A different webcam | Set `PREFER_CAM` / `PREFER_MIC` to part of its name. Run `pc/tools/measure_fov.py` and update `HFOV_DEG` / `VFOV_DEG` in `pc/config.py` |
| Apple Silicon Mac | The project was developed on an Intel Mac. The pinned packages have arm64 builds, but this hasn't been tested. If `./setup.sh` fails on a package, report the exact error rather than unpinning versions |
| Gimbal moves away from the face | The direction signs `PAN_DIR` / `TILT_DIR` in `pc/config.py` belong to the gimbal, not the PC, so normally they need no change. Flip them only if the hardware was rebuilt |
| Port 5001 is taken | `PORT=5002 .venv/bin/python pc/app.py` |

**10. Film the motions without face tracking (optional).** Stop `app.py` first, because only one program can use the Pico port. Then:

```bash
.venv/bin/python pc/tools/demo_motions.py -n 3 --gap 0.7
```

This plays every motion from straight ahead, with a 0.7 s pause at center between motions. To pick motions: `demo_motions.py -n 1 SHY PEEK BREATHE`.

## What you need to install

| Where | What | How |
|---|---|---|
| PC | Python 3.9–3.12 (3.11 recommended) | macOS: `brew install python@3.11`, Windows: python.org |
| PC | Python packages (`pc/requirements.txt`) | `./setup.sh` installs them into `.venv` inside the repository |
| PC | Speech-to-text model (faster-whisper, ~500 MB) | Downloaded automatically on the first `/talk` transcription (needs internet once) |
| Pico | MicroPython | Copy a `.uf2` file ([docs/SETUP.md](docs/SETUP.md#2-install-micropython-on-the-pico-once)) |
| Pico | Firmware `pico/main.py` | `pc/tools/upload_pico.py` |
| macOS | Camera **and microphone** permission for your terminal app | Allow them in the prompts on first run |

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
| `sounddevice` | Microphone loudness (listening nods), `/talk` recording | Optional: without it the app runs with listening off. Needs microphone permission on macOS |
| `faster-whisper` | Local transcription of `/talk` recordings | Optional. Downloads its model (`TALK_MODEL`, default `small`) on first use |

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
  control.py          Control loop: modes (track / animate / search / away / privacy), personality (shy, glance, listening nods), delay compensation, sending to Pico
  behaviors.py        Gesture rules + motion shapes (circle, shutter nod, shy, peek, breathe, yes/no …)
  audio.py            Microphone: speaking / pause detection, /talk recording, local transcription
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
    demo_motions.py   Plays every motion from straight ahead, for filming (app.py stopped)
pico/
  main.py             Pico firmware (MicroPython)
```

Code comments and terminal messages are in Korean.
