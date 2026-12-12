# Architecture

## At a glance

```
[webcam] ─USB─▶ camera_worker.py (child process) ─raw frames (stdout)─▶ devices.CamReader
                                                                          │
  app.py ─┬─ vision_loop  (vision.py)  : face/hand recognition, gestures, HUD ─┤
          │        └─▶ Situation (situation.py): presence, expressions, posture ─▶ lifelog/<date>.csv + photos
          ├─ Listener (audio.py) : mic loudness → speaking / pause / finished; /talk recording + transcription
          │                 └─ notify() ─▶ TelegramBot (telegram_bot.py) ─HTTPS─▶ Telegram chat
          │                                         │ State (state.py)    │
          ├─ control_loop (control.py) : mode decision, target angle ◀────┘
          │        │ "P90.4,T85.2\n" (USB serial, 115200)
          │        ▼
          │   devices.PicoLink ─USB or Wi-Fi (UDP 4210)─▶ [Pico] pico/main.py : spring every 20 ms → servo PWM (GP14, GP15)
          └─ Flask : / (dashboard, web/index.html), /video (MJPEG), /status, /snap,
                     /api/now, /api/day/<date>, /api/month/<y>/<m>, /api/then/<date>, /photo/<kind>/<name>
                     (day and month data come from diary.py, which reads lifelog/)
```

- Two processes (app.py, camera_worker.py) + the Pico
- Threads inside app.py: vision_loop, control_loop, Listener (microphone), transcription (after `/done`), Flask request handling, CamReader reader, Telegram polling, sending and scheduled messages
- Threads exchange values through a single `State` object (vision writes, control reads)

## Responsibilities by file

| File | Responsibility | Change it when |
|---|---|---|
| `config.py` | Every tunable value | Directions, speed, motion size, ports |
| `behaviors.py` | Hand shape → gesture, motion shapes (time → angle offset; most are key frames in `_keys()`) | Adding a gesture or a motion |
| `control.py` | Mode switching, personality (shy, glance, listening nods, droop while away), delay-compensated tracking, sending to Pico | Changing mode rules |
| `audio.py` | Microphone loudness → speaking / pause / finished, `/talk` recording, local transcription | Listening rules, microphone choice |
| `vision.py` | Face (YuNet) and hand (MediaPipe) recognition, on-screen display | Recognizing something new, HUD |
| `devices.py` | Camera process and Pico serial connections, auto-reconnect | How hardware is connected |
| `camera_worker.py` | Opens one camera and streams frames | Camera selection rules |
| `situation.py` | Presence (arrive/leave), sitting time, expressions (smile, drowsy, yawn), posture (too close, slumped), water reminders, smile-photo gift → events, log, notifications | Expression rules, notification text |
| `diary.py` | Reads the log → daily record, sessions, photos, month calendar, the day sentence and condition message (`note()`) | Dashboard numbers and wording |
| `telegram_bot.py` | Telegram notifications, commands (`/talk` `/done` `/peek` `/breathe` `/water` `/later` `/memory` `/privacy` `/back` `/today` `/yesterday` `/status` `/photo`), next-morning reminders, "missed you" message | Bot commands and replies |
| `web/index.html` | Dashboard page (plain HTML/CSS/JS, no build step) | Look of the dashboard |
| `app.py` | Starts threads, web routes | New page or API |
| `pico/main.py` | Receives commands, spring motion, servo PWM | Servo pins, pulse widths |

## Command protocol (PC → Pico)

The same text commands arrive over USB serial or, on a Pico W / 2 W with `/wifi.json`, over Wi-Fi as UDP datagrams to port 4210 (`PICO_UDP_PORT` = `UDP_PORT` in the firmware). Over Wi-Fi the PC finds the Pico by sending `GIMBAL?` (broadcast, or to `PICO_HOST`) and the Pico answers `GIMBAL`; the PC repeats this every second and treats `WIFI_ALIVE_SEC` without an answer as disconnected. The Pico turns Wi-Fi power saving off (otherwise packets arrive hundreds of ms late) and never lets Wi-Fi errors stop the servo loop.

- Format: `P<pan>,T<tilt>\n` (ASCII, degrees, 1 decimal place). E.g. `P90.0,T90.0`
- Ranges: Pan 20–160, Tilt 30–150 (the Pico clamps again)
- Sent only when the target changes (at most 50 per second). The Pico does not reply
- Even when targets arrive sparsely, the Pico moves the current angle toward the target every 20 ms with a critically damped spring, so motion is smooth
  - `acc = STIFF²·(target − current) − 2·STIFF·velocity`, acceleration ≤ A_MAX, velocity ≤ V_MAX
- Manual test: in a serial terminal (e.g. `python -m serial.tools.miniterm <port> 115200`) type `P60,T90` and press Enter

## Mode switching (control.py)

```
          gesture (wave / V), personality, /peek …      motion finished (back to start pose)
 TRACK ─────────────────────────────────────▶ ANIM ─────────────────────────────▶ TRACK
   │  ▲  ▲                                       ▲
   │  │  │ face found again                      │ face found while checking → CIRCLE (greeting)
   ▼  │  │                                       │
 SEARCH ──── not found for AWAY_WAIT s ──▶ AWAY (head drooped) ── every 5–10 min / voice heard ──▶ SEARCH (check)
 (no face for SEARCH_AFTER s + no hand visible)

 X gesture or /privacy (from TRACK, SEARCH, AWAY) ──▶ PRIVACY ── PRIVACY_SEC over or /back ──▶ TRACK
```

- ANIM motions: `CIRCLE` (wave), `SHUTTER` (V; vision.py also saves a candid photo), `SHY`, `GLANCE`, `LISTEN_NOD`, `DEEP_NOD`, `PEEK`, `BREATHE`, `YES` / `NO` / `THINK` (ready for voice questions later). Requests from outside (Telegram) go through `State.request = (kind, time)`
- Personality runs only in TRACK while a face was seen in the last second, at most one at a time, in this order:
  1. Voice events from audio.py (`State.voice_evt`): `PAUSE` → `LISTEN_NOD` (at most every `LISTEN_NOD_GAP` s), `END` → `DEEP_NOD`. Always on unless `LISTEN_ALWAYS = False` (then only in `/talk`)
  2. Eye contact (`State.eye_contact`: FaceMesh `yaw` below `SHY_YAW`, face near the center) for `SHY_STARE_SEC` → `SHY` (random side, then `SHY_COOLDOWN`)
  3. Every `IDLE_MIN`–`IDLE_MAX` s without other motion, while not speaking → `GLANCE`
- PRIVACY: eases (over `LOOKAWAY_TURN`) to 5° inside the pan limit on the gimbal's right (`PAN_DIR` side), head up `LOOKAWAY_UP`, very slow sway; eases back when `State.privacy_until` passes. Meanwhile Situation keeps you "present" but logs no expressions or photos, and Telegram notifications are muted
- AWAY: the droop (`DROOP_DEG`) is a 0–1 value that rises over `DROOP_TURN` s in AWAY and falls in every other mode, so lifting the head to check or greet is slow too
- During ANIM / PRIVACY, Situation treats a missing face as still present (the gimbal looked away on purpose)
- During ANIM, tracking and gestures are ignored. For `GESTURE_COOLDOWN` s afterwards, new gestures are ignored
- Holding a V sign triggers only once (lower the hand and raise it again to repeat)
- While the camera or the Pico is disconnected, nothing moves
- Edge exit: if the last face was outside `EXIT_FRAC` of the half frame and is gone for `EXIT_AFTER` s, the target turns further that way by `EXIT_FOLLOW_FOV` × FOV (from the pose when that frame was captured), and the next SEARCH is centered there

## Listening (audio.py)

- 16 kHz mono, 30 ms blocks. Loudness (RMS) is compared with a slowly adapting noise floor: louder than `VOICE_RATIO` × floor and `VOICE_MIN_RMS` for ~0.1 s = speaking
- After ≥ `PHRASE_MIN` s of speech, a `PHRASE_PAUSE` s gap = `PAUSE`; after ≥ `LISTEN_MIN_TALK` s of talk, a `LISTEN_END_SEC` s gap = `END`
- No content is recognized and nothing is stored outside `/talk`. In `/talk`, audio goes to `lifelog/talks/talk_*.wav` and frames (vision.py) to `talk_*.mp4`; after `/done` a background thread transcribes the wav with faster-whisper (`TALK_MODEL`, `TALK_LANG`, int8 on 2 CPU threads) into `talk_*.txt`
- Microphone: the input whose name contains `PREFER_MIC`; otherwise the default input, switching to the webcam mic when it appears (not during `/talk`)

## Delay-compensated tracking

- Problem: capture → recognition → command takes 0.15–0.35 s. Simply "turn by the error" done quickly applies an error that has already been corrected, overshooting and wobbling
- Solution: the PC runs the same spring as the Pico (`SpringModel`) to estimate and record the gimbal angle; target = **the angle at the moment that frame was captured** + error × `TRACK_K`
- That is why `SPRING_*` and `PAN_MIN…TILT_MAX` in `pc/config.py` must equal those in `pico/main.py` (`check_setup.py` checks this)

## Adding a gesture or motion

1. Add a hand-shape rule in `hand_shape()` in `behaviors.py` (fingers extended `ext[0..3]` = index, middle, ring, pinky)
2. In `GestureDetector.update()`, return its name when the shape is complete
3. Map `gesture → motion` in `GESTURE_ANIM`. For the motion, add key frames `(time, right°, down°)` to `_keys()` (its length goes into `ANIM_SEC` automatically), or special code in `anim_offset()`
   - Key frames should start and end at 0 to stay smooth (frames are joined with a cosine ease)
   - A back-and-forth shorter than 0.3 s gets heavily shrunk by the Pico spring
4. Put size and speed constants in `config.py`

## Life log and daily record

- `situation.py` writes one CSV per day: `pc/lifelog/YYYY-MM-DD.csv` with columns `time,event,detail`
  - Events: `ARRIVE` (detail: how long you were away), `LEAVE` (detail: seconds seated, e.g. `123s`), `SIT_LONG`, `SMILE`, `DROWSY`, `YAWN`, `WAVE`, `CANDID`, `PRIVACY`, `GREET`, `WATER`, `WATER_NUDGE`, `CLOSE`, `SLUMP`, `GIFT`, `TALK_START`, `TALK` (detail: `<seconds>s <file stem>`)
  - Photos in `pc/lifelog/photos/`: `smile_*`, `candid_*` (V sign), `then_*` (old photos you add by hand for "then vs now"); manual snapshots: `pc/snapshots/snap_YYYYMMDD_HHMMSS.jpg`. Names are `<kind>_YYYYMMDD_HHMMSS.jpg`
  - `/talk` recordings and transcripts: `pc/lifelog/talks/`; `/later` items: `pc/lifelog/later.json`
  - All of this is personal data and git-ignored
- `diary.py` rebuilds each day from the CSV, so totals survive restarts
  - Sessions = ARRIVE → LEAVE pairs (LEAVE is logged `AWAY_SEC` after the face was last seen; that delay is subtracted). An ARRIVE without a LEAVE (app was stopped) ends at the last event before the next ARRIVE; today's open session ends now
  - "Work time" = total seated time (face visible), not actual work
  - `note()` picks one message by priority: no record → tired (drowsy + yawns ≥ `NOTE_TIRED_N` and more than half the smiles) → no break (`NOTE_NO_BREAK_H`) → long day (`NOTE_LONG_WORK_H`, with or without smiles) → many smiles (`NOTE_SMILES`) → late night (`NOTE_LATE_HOUR`) → short visit → calm day
- Web API (all JSON, read-only except `/snap`)
  - `/api/now`: present, sitting_sec, away_sec, expression, mode, camera, pico, telegram, mic, speaking, talk, privacy_left
  - `/api/day/<YYYY-MM-DD>`: work_sec, sessions, smiles, drowsy, yawns, first/last, segments `[[start_sec, end_sec]]`, events, photos, strip (3 photos), badges `{waves, candids, waters, talks, talk_sec}`, talks, mood (0 tired – 1 many smiles), sentence, note `{tone, title, text}`
  - `/api/month/<y>/<m>`: days with a record → `{work_sec, smiles, mood}`
  - `/api/then/<YYYY-MM-DD>`: `{then, now}` — a photo from that day and one from 28–60 days earlier (else the newest `then_*` photo)
  - `/photo/<smile|candid|snap|then>/<file name>`: only names matching the photo pattern are served. Talk recordings are never served
- The web server listens on all interfaces (port 5001): anyone on the same network can see the live view and photos
