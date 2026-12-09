# state.py — 스레드끼리 주고받는 값 (vision.py가 쓰고 control.py가 읽음, app.py가 화면·상태로 보여 줌)

import threading

class State:
    def __init__(self):
        self.lock     = threading.Lock()
        self.frame    = None      # HUD까지 그린 최신 화면 (웹 스트리밍용)
        self.raw      = None      # HUD 없는 최신 화면 (텔레그램 /photo 용)
        self.cam_name = ""        # 열린 카메라 이름. 비어 있으면 카메라 없음 → 짐벌을 움직이지 않음
        self.face     = None      # (dx, dy, 프레임 도착 시각) — 가장 큰 얼굴 중심의 화면 가운데 기준 픽셀 오차
        self.gesture  = None      # (제스처 "WAVE"/"V", 시각) — 가장 최근 제스처
        self.hand_t   = 0.0       # 손이 마지막으로 보인 시각
        self.pan      = 90.0      # Pico에 보내는 목표 각도
        self.tilt     = 90.0
        self.mode     = "TRACK"   # TRACK(추적) / ANIM(제스처 동작) / SEARCH(두리번)
