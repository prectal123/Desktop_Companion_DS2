# AGENTS.md — instructions for coding agents

This repository is a life-logging desk companion: a webcam on a 2-axis gimbal (Raspberry Pi Pico + two SG90 servos) follows the user's face and reacts to gestures; the PC logs presence and expressions, shows a daily record on a web dashboard (port 5001) and sends Telegram messages. It moves real hardware, so follow the rules below.
Read in this order: README.md (what and how to run) → this file (rules) → docs/ARCHITECTURE.md (structure, data flow, life log, web API) → docs/SETUP.md (wiring: Pan GP14, Tilt GP15; install).
Personal data is git-ignored and never to be committed or printed: `pc/telegram_token.txt`, `pc/telegram_chat.txt`, `pc/lifelog/` (including `/talk` recordings and transcripts in `lifelog/talks/` and `/later` items in `lifelog/later.json`), `pc/snapshots/`.
Code comments and terminal output are in Korean; `check_setup.py` lines start with `[OK]`, `[WARN]` or `[FAIL]`, followed by the item and, on failure, the fix.
Reply to the user in the language they write in.

## Workflow (fresh checkout)

Setting up on a new PC (what is not in git, permissions, Wi-Fi Pico, Telegram on one PC only): follow README.md → "Moving to another computer" step by step.

Run every command from the repository root. Always use `.venv/bin/python` (Windows: `.venv\Scripts\python`).

1. `./setup.sh` — skip if `.venv` already exists
2. `.venv/bin/python pc/tools/check_setup.py` — for each `[FAIL]` line, apply the fix it states. Exit code 0 means everything passed
3. If the Pico has no firmware yet, or `pico/main.py` changed: `.venv/bin/python pc/tools/upload_pico.py`
4. `.venv/bin/python pc/app.py` — a long-running server. Start it in the background (or in the user's terminal) and check it with `curl -s localhost:5001/status`

## Rules

- **Tell the user before running anything that moves the servos**: `check_setup.py --move`, `upload_pico.py` (moves to 90° on reset), `app.py`, any script writing to the Pico port. A hand or object may be near the gimbal
- **A serial port can be used by only one program**: while `app.py` runs, `upload_pico.py`, `check_setup.py` and `mpremote` fail → stop `app.py` first. Afterwards, ask the user whether to start it again
- **Never run `mpremote` without a port**: the webcam also creates a serial port (VID 0x0000), so auto-selection can pick the wrong one. Use `upload_pico.py`, or `mpremote connect <Pico port>`. The Pico's VID is `0x2E8A`
- **Keep settings in sync**: `SPRING_STIFF/VMAX/AMAX`, `PAN_MIN/MAX`, `TILT_MIN/MAX`, `PICO_UDP_PORT` in `pc/config.py` must equal `STIFF/V_MAX/A_MAX`, the same-named values and `UDP_PORT` in `pico/main.py`. If you change one side, change the other and re-upload the firmware with `upload_pico.py`. `check_setup.py` reports a mismatch as `[FAIL]`
- **macOS camera permission**: only processes started from a terminal app that has camera permission can open the camera. If your shell gets `not authorized to capture video`, the code is not at fault → check everything else with `check_setup.py --no-camera` and ask the user to run camera-dependent commands in their own terminal
- **Tunable values live only in `pc/config.py`**. Do not hard-code new numbers in other files
- Do not delete the user's experiment or backup files (those listed in `.gitignore`)
- When changing behavior, update README.md / docs in English; translations in `docs/ko`, `docs/ru`, `docs/kk` may lag — mention to the user that they need updating

## User feedback → what to change

| The user says | Change |
|---|---|
| "Left/right (up/down) is reversed" / moves away from the face | Sign of `PAN_DIR` / `TILT_DIR` in `pc/config.py` |
| "Too slow to follow" | Raise `TRACK_K` (max 0.9). Beyond that, raise `STIFF` in `pico/main.py` + sync config + upload firmware |
| "Overshoots and comes back / wobbles" | Lower `TRACK_K` (0.6), or raise `CAM_LAT` (0.15) |
| "Corrects again before it arrives" (heavy head, slow servo) | Raise `TRACK_INTERVAL` (seconds between face samples used for tracking; 0 = every frame) |
| "Choppy" | Lower `STIFF` (12). If it is choppy even with smooth commands, it is mechanical — code cannot fix it |
| "Make the circle / shutter nod bigger (faster)" | `CIRCLE_*`, `SHUTTER_AMP` |
| "X privacy turns the wrong way / too long" / "X is hard to trigger" | Turn side follows `PAN_DIR` (the gimbal's own right = image right); `PRIVACY_SEC`, `LOOKAWAY_TURN`, `LOOKAWAY_UP`, `X_HOLD_SEC`; X rule is `_cross()` in `pc/behaviors.py` |
| "Too shy / never shy" / "glances around too often" | `SHY_STARE_SEC`, `SHY_YAW` (HUD shows `yaw`), `SHY_COOLDOWN`; `IDLE_MIN`/`IDLE_MAX` |
| "Nods at noise / doesn't nod when I talk" | `VOICE_RATIO`, `VOICE_MIN_RMS` (`/status` shows `voice_rms`), `PHRASE_*`, `LISTEN_*`; `LISTEN_ALWAYS=False` nods only in `/talk` |
| "Droops too soon / checks too often" | `AWAY_WAIT`, `DROOP_*`, `AWAY_CHECK_*` |
| Shape of a motion (shutter nod, shy, peek, breathe, yes/no) | Key frames in `_keys()` in `pc/behaviors.py`; sizes in `pc/config.py` |
| "Starts looking around too soon (late)" | `SEARCH_AFTER` |
| "Use another camera instead of the webcam" | Environment variable `PREFER_CAM` or `CAM_INDEX` |
| "Keeps moving even though my face is still" / "doesn't use the whole view" | Raise `DEADZONE_FRAC` (0.3 → 0.4–0.5). Also check `HFOV_DEG`/`VFOV_DEG` match the camera |
| New camera, or overshoots on one axis only | Run `pc/tools/measure_fov.py` (app stopped, nobody in view) and set `HFOV_DEG`/`VFOV_DEG` |
| "Loses me when I lean out of frame" / "follows too far after I leave" | `EXIT_FOLLOW_FOV` (how far it keeps turning, fraction of FOV), `EXIT_FRAC` (how close to the edge counts as leaving), `EXIT_AFTER` |
| "Locks onto things in the background" | Raise `FACE_MIN_PX` |
| Dashboard wording / colors | `pc/web/index.html` (text, CSS variables at the top); the day sentence is `sentence()` and the condition message is `note()` in `pc/diary.py` (thresholds `NOTE_*` in config) |
| Telegram message wording | Notification text in `pc/situation.py`, command replies in `pc/telegram_bot.py` |
| "Control it over Wi-Fi" / "unplug the Pico" | Pico W / 2 W only: user runs `upload_pico.py --wifi` in their own terminal (it asks for the Wi-Fi password — never type or store it yourself); see docs/SETUP.md 2b |
| Webcam connected but no picture | `pc/tools/cam_check.py`; frame drops at certain angles: `pc/tools/move_cam_test.py` (cable) |

## Verification

`GET /status` while `app.py` is running:

```json
{"camera": "ABKO APC480 SD WEBCAM", "pico": "connected: /dev/cu.usbmodem1401", "pico_connected": true,
 "mode": "TRACK", "gesture": null, "pan": 92.3, "tilt": 88.0,
 "face_dx": -12, "face_dy": 5, "face_age": 0.04}
```

| Field | Healthy value |
|---|---|
| `camera` | Webcam name. `""` means no camera / reconnecting (gimbal stopped) |
| `pico_connected` | `true` |
| `mode` | `TRACK` / `ANIM` / `SEARCH` / `AWAY` (head drooped, waiting) / `PRIVACY` |
| `mic`, `voice_rms`, `speaking` | Microphone name (empty = none), loudness 0–1, speaking now |
| `face_dx`, `face_dy` | Face position relative to the frame center (px; right and down are +). With correct tracking, it shrinks to within a few tens of px while the face is still |
| `face_age` | Seconds since the last face detection. Below 0.1 while a face is visible |
| `pan`, `tilt` | Target angles sent to the Pico. Stuck at 20/160 or 30/150 means a reversed direction sign or a misaligned horn |

- Direction check: log `/status` every 0.25 s for a few seconds and see whether `pan` moves when the face error (`face_dx`) grows, and the error then shrinks. If the error only grows and `pan` runs to a limit, the `PAN_DIR` sign is reversed
- If you can open the dashboard (http://localhost:5001) in a browser, check the `Mode:` label and face box in the live view
- Dashboard and daily record without hardware: `from app import app; app.run(port=5002)` from `pc/` serves the web pages only (no camera or servo threads)
- Checks without hardware: `python -m py_compile pc/*.py`, `check_setup.py --no-camera` (only the Pico item fails without a Pico)
