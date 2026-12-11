# Architecture

## At a glance

```
[webcam] ─USB─▶ camera_worker.py (child process) ─raw frames (stdout)─▶ devices.CamReader
                                                                          │
  app.py ─┬─ vision_loop  (vision.py)  : face/hand recognition, gestures, HUD ─┤
          │        └─▶ Situation (situation.py): presence, expressions ─▶ lifelog/<date>.csv + smile photos
          │                 └─ notify() ─▶ TelegramBot (telegram_bot.py) ─HTTPS─▶ Telegram chat
          │                                         │ State (state.py)    │
          ├─ control_loop (control.py) : mode decision, target angle ◀────┘
          │        │ "P90.4,T85.2\n" (USB serial, 115200)
          │        ▼
          │   devices.PicoLink ─USB─▶ [Pico] pico/main.py : spring every 20 ms → servo PWM (GP14, GP15)
          └─ Flask : / (dashboard, web/index.html), /video (MJPEG), /status, /snap,
                     /api/now, /api/day/<date>, /api/month/<y>/<m>, /photo/<kind>/<name>
                     (day and month data come from diary.py, which reads lifelog/)
```

- Two processes (app.py, camera_worker.py) + the Pico
- Threads inside app.py: vision_loop, control_loop, Flask request handling, CamReader reader, Telegram polling and sending
- Threads exchange values through a single `State` object (vision writes, control reads)

## Responsibilities by file

| File | Responsibility | Change it when |
|---|---|---|
| `config.py` | Every tunable value | Directions, speed, motion size, ports |
| `behaviors.py` | Hand shape → gesture, motion shapes (time → angle offset) | Adding a gesture or a motion |
| `control.py` | Mode switching, delay-compensated tracking, sending to Pico | Changing mode rules |
| `vision.py` | Face (YuNet) and hand (MediaPipe) recognition, on-screen display | Recognizing something new, HUD |
| `devices.py` | Camera process and Pico serial connections, auto-reconnect | How hardware is connected |
| `camera_worker.py` | Opens one camera and streams frames | Camera selection rules |
| `situation.py` | Presence (arrive/leave), sitting time, expressions (smile, drowsy, yawn) → events, log, notifications | Expression rules, notification text |
| `diary.py` | Reads the log → daily record, sessions, photos, month calendar, the day sentence and condition message (`note()`) | Dashboard numbers and wording |
| `telegram_bot.py` | Telegram notifications and commands (`/status`, `/photo`, `/today`, `/yesterday`) | Bot commands and replies |
| `web/index.html` | Dashboard page (plain HTML/CSS/JS, no build step) | Look of the dashboard |
| `app.py` | Starts threads, web routes | New page or API |
| `pico/main.py` | Receives commands, spring motion, servo PWM | Servo pins, pulse widths |

## Serial protocol (PC → Pico)

- Format: `P<pan>,T<tilt>\n` (ASCII, degrees, 1 decimal place). E.g. `P90.0,T90.0`
- Ranges: Pan 20–160, Tilt 30–150 (the Pico clamps again)
- Sent only when the target changes (at most 50 per second). The Pico does not reply
- Even when targets arrive sparsely, the Pico moves the current angle toward the target every 20 ms with a critically damped spring, so motion is smooth
  - `acc = STIFF²·(target − current) − 2·STIFF·velocity`, acceleration ≤ A_MAX, velocity ≤ V_MAX
- Manual test: in a serial terminal (e.g. `python -m serial.tools.miniterm <port> 115200`) type `P60,T90` and press Enter

## Mode switching (control.py)

```
          gesture (wave / V)                       motion finished (return to start pose)
 TRACK ─────────────────────────▶ ANIM ─────────────────────────────▶ TRACK
   │  ▲                                ▲
   │  │ face found again               │ gesture
   ▼  │                                │
 SEARCH ───────────────────────────────┘
 (no face for SEARCH_AFTER s + no hand visible)
```

- During ANIM, tracking and gestures are ignored. For `GESTURE_COOLDOWN` s afterwards, new gestures are ignored
- Holding a V sign triggers only once (lower the hand and raise it again to repeat)
- While the camera or the Pico is disconnected, nothing moves
- Edge exit: if the last face was outside `EXIT_FRAC` of the half frame and is gone for `EXIT_AFTER` s, the target turns further that way by `EXIT_FOLLOW_FOV` × FOV (from the pose when that frame was captured), and the next SEARCH is centered there

## Delay-compensated tracking

- Problem: capture → recognition → command takes 0.15–0.35 s. Simply "turn by the error" done quickly applies an error that has already been corrected, overshooting and wobbling
- Solution: the PC runs the same spring as the Pico (`SpringModel`) to estimate and record the gimbal angle; target = **the angle at the moment that frame was captured** + error × `TRACK_K`
- That is why `SPRING_*` and `PAN_MIN…TILT_MAX` in `pc/config.py` must equal those in `pico/main.py` (`check_setup.py` checks this)

## Adding a gesture or motion

1. Add a hand-shape rule in `hand_shape()` in `behaviors.py` (fingers extended `ext[0..3]` = index, middle, ring, pinky)
2. In `GestureDetector.update()`, return its name when the shape is complete
3. Map `gesture → motion` in `GESTURE_ANIM`, its length in `ANIM_SEC`, and time → (pan, tilt) offset in `anim_offset()`
   - Offsets should start and end at 0 to stay smooth (see `_ramp`)
   - A back-and-forth shorter than 0.3 s gets heavily shrunk by the Pico spring
4. Put size and speed constants in `config.py`

## Life log and daily record

- `situation.py` writes one CSV per day: `pc/lifelog/YYYY-MM-DD.csv` with columns `time,event,detail`
  - Events: `ARRIVE` (detail: how long you were away), `LEAVE` (detail: seconds seated, e.g. `123s`), `SIT_LONG`, `SMILE`, `DROWSY`, `YAWN`
  - Smile photos: `pc/lifelog/photos/smile_YYYYMMDD_HHMMSS.jpg`; manual snapshots: `pc/snapshots/snap_YYYYMMDD_HHMMSS.jpg`
  - All of this is personal data and git-ignored
- `diary.py` rebuilds each day from the CSV, so totals survive restarts
  - Sessions = ARRIVE → LEAVE pairs (LEAVE is logged `AWAY_SEC` after the face was last seen; that delay is subtracted). An ARRIVE without a LEAVE (app was stopped) ends at the last event before the next ARRIVE; today's open session ends now
  - "Work time" = total seated time (face visible), not actual work
  - `note()` picks one message by priority: no record → tired (drowsy + yawns ≥ `NOTE_TIRED_N` and more than half the smiles) → no break (`NOTE_NO_BREAK_H`) → long day (`NOTE_LONG_WORK_H`, with or without smiles) → many smiles (`NOTE_SMILES`) → late night (`NOTE_LATE_HOUR`) → short visit → calm day
- Web API (all JSON, read-only except `/snap`)
  - `/api/now`: present, sitting_sec, away_sec, expression, mode, camera, pico, telegram
  - `/api/day/<YYYY-MM-DD>`: work_sec, sessions, smiles, drowsy, yawns, first/last, segments `[[start_sec, end_sec]]`, events, photos, sentence, note `{tone, title, text}`
  - `/api/month/<y>/<m>`: days with a record → `{work_sec, smiles}`
  - `/photo/<smile|snap>/<file name>`: only names matching the photo pattern are served
- The web server listens on all interfaces (port 5001): anyone on the same network can see the live view and photos
