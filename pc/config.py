# config.py — 조절 가능한 값 전부. 하드웨어를 바꾸거나 움직임을 다듬을 때는 이 파일만 고치면 됨
# 환경 변수로 덮어쓸 수 있는 값: PREFER_CAM, CAM_INDEX, PICO_PORT, PORT

import os

# ── 카메라 ─────────────────────────────────────────────────────────────
PREFER_CAM = os.environ.get("PREFER_CAM", "WEBCAM")  # macOS: 이름에 이 문자열이 들어간 카메라만 엶 (없으면 다시 나타날 때까지 대기)
CAM_INDEX  = os.environ.get("CAM_INDEX")             # 지정하면 이름 대신 이 번호의 카메라를 엶 (Windows/Linux, 또는 이름으로 못 찾을 때)
W, H       = 640, 480
HFOV_DEG   = 70.0     # 웹캠 가로 화각(대략) — 화면상 픽셀 오차를 각도로 바꿀 때 사용
VFOV_DEG   = 52.0     # 웹캠 세로 화각(대략)
CAM_LAT    = 0.1      # 카메라가 찍은 순간부터 PC에 프레임이 도착하기까지(대략, 초)
OPEN_GRACE = 6.0      # 카메라 프로세스를 띄운 뒤 첫 프레임까지 기다리는 시간(초)
LOST_SEC   = 0.5      # 프레임이 이만큼 안 오면 끊긴 것으로 보고 카메라 프로세스를 다시 띄움(초)
RETRY_DELAY = 0.5     # 끊긴 뒤 다시 열기 전 대기(초)

# ── Pico / 서보 ────────────────────────────────────────────────────────
PICO_PORT = os.environ.get("PICO_PORT")   # 없으면 Raspberry Pi 제조사 ID(VID 0x2E8A)로 자동 탐지
BAUD      = 115200
PAN_MIN, PAN_MAX   = 20, 160              # ↓ pico/main.py의 같은 이름 값과 반드시 같게
TILT_MIN, TILT_MAX = 30, 150
SPRING_STIFF = 15.0                       # pico/main.py의 STIFF
SPRING_VMAX  = 300.0                      # pico/main.py의 V_MAX
SPRING_AMAX  = 3000.0                     # pico/main.py의 A_MAX
MODEL_TICK   = 0.02                       # pico/main.py의 TICK_MS(20ms)와 같게

# ── 방향 (짐벌을 다시 조립하면 확인) ──────────────────────────────────
PAN_DIR  = -1   # 짐벌이 얼굴 반대쪽으로 좌우 이동하면 부호를 바꿈
TILT_DIR = 1    # 짐벌이 얼굴 반대쪽으로 위아래 이동하면 부호를 바꿈. 동작(끄덕임 등)의 "아래" 방향도 이 값을 따름

# ── 얼굴 추적 ──────────────────────────────────────────────────────────
TRACKING     = True
TRACK_K      = 0.8    # 찍힌 순간 오차 중 한 번에 보정할 비율. 목표를 지나치면 0.6으로
DEADZONE_DEG = 2.0    # 이보다 작은 오차는 무시
FACE_MAX_AGE = 0.5    # 이보다 오래된 얼굴 감지는 무시(초)
HAND_EVERY   = 2      # 손 인식을 몇 프레임마다 할지 (CPU 절약)

# ── 모드 전환: TRACK(추적) / ANIM(제스처 동작) / SEARCH(두리번) ──────
SEARCH_AFTER      = 2.0   # 얼굴을 이만큼 못 보면 두리번 시작(초)
HAND_HOLDS_SEARCH = 1.0   # 손이 최근 이만큼 안에 보였으면 두리번하지 않음 (손에 얼굴이 가렸을 수 있음)
GESTURE_COOLDOWN  = 1.0   # 동작이 끝난 뒤 이만큼은 새 제스처 무시(초)

# ── 제스처 판별 ────────────────────────────────────────────────────────
V_HOLD_SEC     = 0.6    # 브이를 이만큼 유지해야 인정(초)
V_REARM_SEC    = 0.5    # 브이로 한 번 동작한 뒤, 손을 이만큼 내렸다가 다시 해야 또 인정(초)
WAVE_WINDOW    = 1.5    # 흔들기를 판단하는 최근 구간(초)
WAVE_MIN_SWING = 30     # 한 번 흔들 때 손목이 좌우로 움직여야 하는 최소 거리(px)
WAVE_REVERSALS = 2      # 방향을 이만큼 바꿔야 흔들기로 인정 (좌→우→좌)

# ── 동작 모양 (°, 초). Pico 스프링이 빠른 움직임을 조금 줄여 실제 크기는 약 80~90% ──
CIRCLE_R, CIRCLE_PERIOD, CIRCLE_TURNS = 15.0, 1.0, 2    # 흔들기 → 원 돌리기: 반지름, 한 바퀴 시간, 바퀴 수
NOD_AMP, NOD_PERIOD, NOD_COUNT        = 15.0, 0.6, 2    # 브이 → 끄덕임: 숙이는 각도, 한 번 시간, 횟수
SEARCH_PAN,  SEARCH_PAN_PERIOD        = 30.0, 5.0       # 두리번: 좌우 폭, 왕복 시간
SEARCH_TILT, SEARCH_TILT_PERIOD       = 5.0, 3.3        #         위아래 폭 (주기를 어긋나게 해 자연스럽게)

# ── 웹 / 화면 ──────────────────────────────────────────────────────────
PORT         = int(os.environ.get("PORT", 5001))
HUD_HOLD_SEC = 1.5    # 화면의 Face/Hand YES 표시를 마지막 감지 후 이만큼 유지(초)
SAVE_DIR     = os.path.join(os.path.dirname(os.path.abspath(__file__)), "snapshots")
MODEL_PATH   = os.path.join(os.path.dirname(os.path.abspath(__file__)), "yunet.onnx")
