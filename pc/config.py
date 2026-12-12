# config.py — 조절 가능한 값 전부. 하드웨어를 바꾸거나 움직임을 다듬을 때는 이 파일만 고치면 됨
# 환경 변수로 덮어쓸 수 있는 값: PREFER_CAM, PREFER_MIC, CAM_INDEX, PICO_PORT, PICO_LINK, PICO_HOST, PORT, TRACK_LOG, SIT_REMIND_MIN, TELEGRAM_TOKEN

import os

# ── 카메라 ─────────────────────────────────────────────────────────────
PREFER_CAM = os.environ.get("PREFER_CAM", "WEBCAM")  # macOS: 이름에 이 문자열이 들어간 카메라만 엶 (없으면 다시 나타날 때까지 대기)
CAM_INDEX  = os.environ.get("CAM_INDEX")             # 지정하면 이름 대신 이 번호의 카메라를 엶 (Windows/Linux, 또는 이름으로 못 찾을 때)
W, H       = 640, 480
HFOV_DEG   = 30.0     # 웹캠 가로 화각(ABKO APC480, 사용자 실측 약 30°) — 화면상 픽셀 오차를 각도로 바꿀 때 사용
VFOV_DEG   = 23.0     # 세로 화각: 가로 30°에서 4:3 비율로 계산. 추적이 위아래로 넘치면 pc/tools/measure_fov.py로 실측
CAM_LAT    = 0.1      # 카메라가 찍은 순간부터 PC에 프레임이 도착하기까지(대략, 초)
OPEN_GRACE = 6.0      # 카메라 프로세스를 띄운 뒤 첫 프레임까지 기다리는 시간(초)
LOST_SEC   = 0.5      # 프레임이 이만큼 안 오면 끊긴 것으로 보고 카메라 프로세스를 다시 띄움(초)
RETRY_DELAY = 0.5     # 끊긴 뒤 다시 열기 전 대기(초)

# ── Pico / 서보 ────────────────────────────────────────────────────────
TRACK_LOG = os.environ.get("TRACK_LOG")   # 지정하면 제어 루프의 매 틱(20ms)을 이 CSV 파일에 기록 (분석용)
PICO_PORT = os.environ.get("PICO_PORT")   # 없으면 Raspberry Pi 제조사 ID(VID 0x2E8A)로 자동 탐지
PICO_LINK = os.environ.get("PICO_LINK", "auto")   # usb / wifi / auto (USB로 꽂혀 있으면 USB, 없으면 와이파이로 찾음)
PICO_HOST = os.environ.get("PICO_HOST")   # 와이파이: Pico IP를 직접 지정. 없으면 같은 네트워크에 방송("GIMBAL?")해서 찾음
PICO_UDP_PORT = 4210                      # pico/main.py의 UDP_PORT와 같게
WIFI_ALIVE_SEC = 3.0                      # 와이파이로 연결된 Pico가 이만큼 응답이 없으면 끊긴 것으로 봄(초)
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
DEADZONE_FRAC = 0.3    # 얼굴 중심이 화면 중심에서 (반폭·반높이의) 이 비율 안이면 안 움직임. 0.3 = 가로 ±96px, 세로 ±72px. 시야를 더 쓰려면 올림(0.5까지)
TRACK_INTERVAL = 0.0  # 얼굴 위치를 목표에 반영하는 최소 간격(초). 0이면 매 프레임. 늘리면 짐벌이 도착할 시간을 주고 다음 보정
FACE_MAX_AGE = 0.5    # 이보다 오래된 얼굴 감지는 무시(초)
FACE_MIN_PX  = 50     # 얼굴 상자 너비가 이보다 작으면 무시(px). 책상 앞 사람은 보통 100px 이상, 멀리 있는 사람·물건은 20~30px
HAND_EVERY   = 2      # 손 인식을 몇 프레임마다 할지 (CPU 절약)

# ── 모드 전환: TRACK(추적) / ANIM(제스처 동작) / SEARCH(두리번) ──────
SEARCH_AFTER      = 2.0   # 얼굴을 이만큼 못 보면 두리번 시작(초)
EXIT_FRAC         = 0.6   # 마지막으로 본 얼굴이 화면 중심에서 (반폭·반높이의) 이 비율 밖이었으면 "가장자리로 나갔다"고 봄
EXIT_AFTER        = 0.3   # 가장자리에서 얼굴이 이만큼 안 보이면 나간 쪽으로 따라감(초). 감지가 잠깐 끊기는 것과 구분
EXIT_FOLLOW_FOV   = 1.0   # 나간 쪽으로 화각의 이 비율만큼 더 돌림 (가로 30°면 30°). 그 자리를 중심으로 두리번
HAND_HOLDS_SEARCH = 1.0   # 손이 최근 이만큼 안에 보였으면 두리번하지 않음 (손에 얼굴이 가렸을 수 있음)
GESTURE_COOLDOWN  = 1.0   # 동작이 끝난 뒤 이만큼은 새 제스처 무시(초)

# ── 제스처 판별 ────────────────────────────────────────────────────────
V_HOLD_SEC     = 0.6    # 브이를 이만큼 유지해야 인정(초)
V_REARM_SEC    = 0.5    # 브이로 한 번 동작한 뒤, 손을 이만큼 내렸다가 다시 해야 또 인정(초)
X_HOLD_SEC     = 0.5    # 두 검지로 X를 이만큼 유지해야 인정(초) → 딴청
WAVE_WINDOW    = 1.5    # 흔들기를 판단하는 최근 구간(초)
WAVE_MIN_SWING = 30     # 한 번 흔들 때 손목이 좌우로 움직여야 하는 최소 거리(px)
WAVE_REVERSALS = 2      # 방향을 이만큼 바꿔야 흔들기로 인정 (좌→우→좌)

# ── 동작 모양 (°, 초). Pico 스프링이 빠른 움직임을 조금 줄여 실제 크기는 약 80~90% ──
CIRCLE_R, CIRCLE_PERIOD, CIRCLE_TURNS = 15.0, 1.0, 2    # 흔들기 → 원 돌리기: 반지름, 한 바퀴 시간, 바퀴 수
SHUTTER_AMP    = 15.0   # 브이 → 셔터 끄덕: 아래로 콕 찍었다 튕겨 올라오는 각도(°). 그 순간 사진(candid)을 남김
SEARCH_PAN,  SEARCH_PAN_PERIOD        = 30.0, 5.0       # 두리번: 좌우 폭, 왕복 시간
SEARCH_TILT, SEARCH_TILT_PERIOD       = 5.0, 3.3        #         위아래 폭 (주기를 어긋나게 해 자연스럽게)
PRIVACY_SEC    = 90.0   # 두 검지 X → 프라이버시: 옆으로 고개를 돌리고 있는 시간(초). 텔레그램 /back 으로 일찍 끝낼 수 있음
LOOKAWAY_TURN  = 1.2    # 프라이버시: 돌아보는 데·돌아오는 데 걸리는 시간(초)
LOOKAWAY_UP    = 8.0    # 프라이버시: 고개를 살짝 드는 각도(°). 천장 보는 척

# ── 성격: 수줍음·딴짓·기다림 (control.py) ─────────────────────────────
SHY_STARE_SEC  = 3.0    # 정면으로 눈을 이만큼 계속 마주치면 수줍게 고개를 돌림(초)
SHY_YAW        = 0.06   # 정면으로 본다고 볼 고개 돌림 한계 (코가 눈 사이 가운데에서 벗어난 정도, HUD의 yaw)
SHY_PAN, SHY_DOWN = 20.0, 8.0   # 수줍음: 옆으로 돌리는 각도, 숙이는 각도(°)
SHY_COOLDOWN   = 90.0   # 한 번 수줍어한 뒤 이만큼은 다시 안 함(초)
IDLE_MIN, IDLE_MAX = 120.0, 300.0   # 얼굴이 가만히 있을 때 이 사이 무작위 간격(초)으로 한 번씩 딴 데를 봄
GLANCE_PAN, GLANCE_UP = 25.0, 6.0   # 딴 데 보기: 옆으로·위로 돌리는 각도(°)
AWAY_WAIT      = 10.0   # 두리번해도 못 찾고 이만큼 지나면 고개를 떨굼(초)
DROOP_DEG      = 25.0   # 고개 떨굼 각도(°)
DROOP_TURN     = 3.0    # 고개를 떨구는 데·드는 데 걸리는 시간(초). 천천히
AWAY_CHECK_MIN, AWAY_CHECK_MAX = 5.0, 10.0   # 떨군 동안 이 사이 무작위 간격(분)으로 고개를 들어 돌아왔는지 확인
AWAY_CHECK_SEC = 8.0    # 확인할 때 두리번하는 시간(초)
YESNO_AMP      = 13.0   # 예: 끄덕 두 번 / 아니오: 좌우 도리도리 (°). (나중에 음성 질문·LLM이 씀)

# ── 듣기: 마이크 소리 크기로 말·쉼 판단 (audio.py) ───────────────────
PREFER_MIC     = os.environ.get("PREFER_MIC", "WEBCAM")   # 이름에 이 문자열이 들어간 마이크를 씀. 없으면 기본 마이크, 웹캠이 다시 꽂히면 바꿈
LISTEN_ALWAYS  = True   # True: 평소에도 말하면 맞장구 끄덕임. False: /talk 듣기 모드에서만
VOICE_RATIO    = 3.0    # 소리가 주변 소음의 이 배 이상이면 말소리로 봄
VOICE_MIN_RMS  = 0.004  # 이보다 작은 소리는 무시 (0~1 크기). 웹 /status 의 voice_rms 로 조정
PHRASE_MIN     = 0.8    # 이만큼 이상 말한 뒤 쉬어야 "한마디"로 봄(초)
PHRASE_PAUSE   = 0.35   # 말이 이만큼 끊기면 한마디가 끝난 것(초) → 작은 끄덕
LISTEN_END_SEC = 1.5    # 말이 이만큼 끊기면 이야기가 끝난 것(초) → 깊은 끄덕
LISTEN_MIN_TALK = 4.0   # 이만큼 이상 이야기했을 때만 깊은 끄덕(초)
LISTEN_NOD, DEEP_NOD = 6.0, 12.0   # 맞장구 끄덕 / 깊은 끄덕 각도(°)
LISTEN_NOD_GAP = 2.0    # 맞장구 끄덕 사이 최소 간격(초)
TALK_TRANSCRIBE = True  # /done 뒤에 녹음을 글로 받아씀 (faster-whisper, 노트북 안에서만)
TALK_MODEL, TALK_LANG = "small", "ko"   # 받아쓰기 모델 크기, 언어 (kk, en, …)
BREATHE_IN, BREATHE_OUT, BREATHE_N, BREATHE_AMP = 4.0, 5.0, 4, 12.0   # /breathe: 들숨·날숨 초, 횟수, 고개 드는 각도(°)
PEEK_PAN       = 35.0   # /peek: 좌우로 둘러보는 각도(°)

# ── 상황 파악: 자리·앉은 시간·표정 (situation.py) ─────────────────────
MESH_EVERY     = 2      # 표정용 얼굴 랜드마크(MediaPipe FaceMesh)를 몇 프레임마다 할지. 손 인식과 번갈아 실행
AWAY_SEC       = 15.0   # 얼굴이 이만큼 안 보이면 자리를 떠난 것으로 봄(초). 짐벌이 두리번거리는 시간보다 길게
SIT_REMIND_MIN = float(os.environ.get("SIT_REMIND_MIN", 50))   # 이만큼 계속 앉아 있으면 스트레칭 알림, 이후 같은 간격으로 반복(분)
BASE_SAMPLES   = 300    # 평소 표정 값을 최근 몇 개 표본의 중앙값으로 잡을지 (MESH_EVERY=2, 30fps면 약 20초)
SMILE_WIDTH    = 1.08   # 입 너비가 평소의 이 배 이상이고
SMILE_LIFT     = 0.012  # 입꼬리가 평소보다 얼굴 높이의 이만큼 이상 올라가면 웃음
SMILE_HOLD     = 0.8    # 웃음을 이만큼 유지해야 인정(초)
EYES_CLOSED    = 0.7    # 눈 뜬 정도가 평소의 이 배 아래면 감은 것 (측정: 뜸 0.35~0.45, 감음 0.25 전후)
DROWSY_SEC     = 2.0    # 눈을 이만큼 계속 감고 있으면 졸음 (깜빡임은 0.1~0.4초)
PITCH_TOL      = 0.08   # 고개 각도(코끝 위치)가 평소와 이만큼 넘게 다르면 눈 감음을 세지 않음 (숙여서 키보드·폰을 볼 때)
YAWN_MOUTH     = 0.55   # 입 벌림(세로/가로)이 이보다 크면 하품 후보 (말할 때는 0.2~0.4)
YAWN_SEC       = 1.2    # 그 상태가 이만큼 계속되면 하품
YAWN_ALERT_N, YAWN_ALERT_MIN = 3, 10   # 최근 10분에 하품 3번이면 알림
COOLDOWN_MIN   = {"SMILE": 5, "DROWSY": 10, "YAWNS": 15, "CLOSE": 120, "SLUMP": 60}   # 같은 알림(웃음은 사진 저장)을 다시 하기 전 최소 간격(분)
CLOSE_RATIO    = 1.25   # 얼굴 상자가 오늘 평소 크기의 이 배 이상이면 "화면에 너무 가까이"
CLOSE_REMIND_MIN = 100  # 가까이 앉은 시간이 한 번 앉은 동안 이만큼(분) 넘으면 알림
SLUMP_PITCH    = 0.12   # 고개가 평소보다 이만큼 숙여져 있거나(코끝 위치) 얼굴이 안 보이는데 자리에 있으면 "축 처짐" 후보
SLUMP_MIN      = 5.0    # 최근 이만큼(분) 중 80% 이상 처져 있으면 "힘든 날?" 알림
WATER_EVERY_MIN = 120   # 앉아 있는 동안 이만큼(분)마다 물 마시기 알림. /water 로 답하면 한 바퀴 돎
GIFT_DELAY_MIN = 30     # 웃음 사진은 바로 보내지 않고, 찍고 이만큼(분) 지난 뒤 자리를 뜰 때 하루 한 장 "선물"로 보냄
MISS_HOURS     = 24     # 이만큼(시간) 못 만나면 "아직 여기 있어요" 메시지 (하루 한 번)
MORNING_HOUR   = 9      # /later 로 맡긴 일은 다음 날 처음 앉을 때, 늦어도 이 시각에 알려 줌
LIFELOG_DIR    = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lifelog")   # 날짜별 이벤트 CSV + 웃음 사진

# ── 하루 메시지 (diary.py note()): 대시보드 맨 위·텔레그램 /today 에 뜨는 한마디의 기준 ──
NOTE_TIRED_N     = 4      # 졸음+하품이 이만큼 이상이면 "지쳐 보였어요"
NOTE_LONG_WORK_H = 5.0    # 일한 시간이 이만큼(시간) 이상이면 "오래 버텼어요"
NOTE_NO_BREAK_H  = 2.0    # 한 번에 이만큼(시간) 넘게 앉아 있었으면 "중간에 일어나요"
NOTE_SMILES      = 10     # 웃음이 이만큼 이상이면 "많이 웃었어요"
NOTE_LATE_HOUR   = 23     # 마지막 기록이 이 시각 이후면 "늦게까지"

# ── 텔레그램 봇 (telegram_bot.py) ─────────────────────────────────────
# 토큰: 환경 변수 TELEGRAM_TOKEN, 또는 pc/telegram_token.txt 첫 줄 (git에 올라가지 않음). 없으면 봇 꺼짐
_TOKEN_FILE    = os.path.join(os.path.dirname(os.path.abspath(__file__)), "telegram_token.txt")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN") or (open(_TOKEN_FILE).read().strip() if os.path.exists(_TOKEN_FILE) else "")
TELEGRAM_CHAT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "telegram_chat.txt")   # 처음 /start 보낸 대화방 = 주인. 알림은 여기로만

# ── 웹 / 화면 ──────────────────────────────────────────────────────────
PORT         = int(os.environ.get("PORT", 5001))
HUD_HOLD_SEC = 1.5    # 화면의 Face/Hand YES 표시를 마지막 감지 후 이만큼 유지(초)
SAVE_DIR     = os.path.join(os.path.dirname(os.path.abspath(__file__)), "snapshots")
MODEL_PATH   = os.path.join(os.path.dirname(os.path.abspath(__file__)), "yunet.onnx")
