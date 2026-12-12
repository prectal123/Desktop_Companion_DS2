# state.py — 스레드끼리 주고받는 값 (vision.py·audio.py가 쓰고 control.py가 읽음, app.py가 화면·상태로 보여 줌)

import threading

class State:
    def __init__(self):
        self.lock     = threading.Lock()
        self.frame    = None      # HUD까지 그린 최신 화면 (웹 스트리밍용)
        self.raw      = None      # HUD 없는 최신 화면 (텔레그램 /photo 용)
        self.cam_name = ""        # 열린 카메라 이름. 비어 있으면 카메라 없음 → 짐벌을 움직이지 않음
        self.face     = None      # (dx, dy, 프레임 도착 시각) — 가장 큰 얼굴 중심의 화면 가운데 기준 픽셀 오차
        self.face_w   = 0         # 그 얼굴 상자의 너비(px) — 화면에 가까이 앉았는지
        self.eye_contact = False  # 지금 정면으로 카메라를 보고 있는지 (수줍음)
        self.gesture  = None      # (제스처 "WAVE"/"V"/"X", 시각) — 가장 최근 제스처
        self.hand_t   = 0.0       # 손이 마지막으로 보인 시각
        self.pan      = 90.0      # Pico에 보내는 목표 각도
        self.tilt     = 90.0
        self.mode     = "TRACK"   # TRACK(추적) / ANIM(동작) / SEARCH(두리번) / PRIVACY(고개 돌림) / AWAY(고개 떨굼)
        self.anim_kind = None     # ANIM 중인 동작 이름
        self.request  = None      # (동작 이름, 시각) — 텔레그램 등 바깥에서 요청한 동작 (/peek, /breathe, /water …)
        self.privacy_until = 0.0  # 이 시각까지 프라이버시 (X 제스처, /privacy). 0으로 바꾸면 바로 끝
        # 듣기 (audio.py)
        self.mic_name = ""        # 쓰는 마이크 이름
        self.voice_rms = 0.0      # 지금 소리 크기 (0~1)
        self.speaking = False     # 지금 말하는 중
        self.voice_evt = None     # ("PAUSE" 한마디 끝 / "END" 이야기 끝, 시각)
        self.talk     = None      # /talk 듣기 모드: {"start": 시각, "stem": 파일 이름, "video": cv2.VideoWriter}
