# behaviors.py — 손 제스처 판별 + 짐벌 동작(애니메이션) 정의
#   손바닥 펴고 좌우로 흔들기(WAVE) → 고개를 원형으로 빙빙(CIRCLE)
#   브이(V) 0.6초 유지             → 끄덕끄덕(NOD)
#   얼굴을 놓침                     → 제자리에서 두리번(SEARCH)
# 동작은 "시작 위치 기준 오프셋(°)"을 시간 함수로 돌려주고, cam_test.py의 track_loop가 20ms마다 보냄

import math, collections

# ── 제스처 판별 ───────────────────────────────────────────────────────
V_HOLD_SEC     = 0.6    # 브이를 이만큼 유지해야 인정(초)
V_REARM_SEC    = 0.5    # 브이로 한 번 동작한 뒤, 손을 이만큼 내렸다가 다시 해야 또 인정(초)
WAVE_WINDOW    = 1.5    # 흔들기를 판단하는 최근 구간(초)
WAVE_MIN_SWING = 30     # 한 번 흔들 때 손목이 좌우로 움직여야 하는 최소 거리(px)
WAVE_REVERSALS = 2      # 방향을 이만큼 바꿔야 흔들기로 인정 (좌→우→좌)

TIP = (8, 12, 16, 20)   # 검지·중지·약지·소지 끝 (MediaPipe 관절 번호)
PIP = (6, 10, 14, 18)   # 각 손가락 가운데 마디

def hand_shape(lm, w, h):
    # 손가락 끝이 가운데 마디보다 손목에서 충분히 멀면 펴진 것. 엄지는 판별이 불안정해 보지 않음
    pts = [(p.x * w, p.y * h) for p in lm.landmark]
    wx, wy = pts[0]
    dist = lambda i: math.hypot(pts[i][0] - wx, pts[i][1] - wy)
    ext = [dist(t) > dist(p) * 1.1 for t, p in zip(TIP, PIP)]
    if all(ext):
        shape = "OPEN"
    elif ext[0] and ext[1] and not ext[2] and not ext[3]:
        shape = "V"
    else:
        shape = None
    return shape, (int(wx), int(wy))

class GestureDetector:
    def __init__(self):
        self.wrist_x  = collections.deque()   # (시각, 손목 x) — 손바닥을 편 동안만
        self.v_since  = None
        self.v_last   = 0.0
        self.v_armed  = True

    def update(self, shapes, now):
        # shapes: [(모양, (손목x, 손목y)), ...] 이번 프레임의 손들. 제스처가 완성되면 "WAVE" / "V" 반환
        open_hand = next((wr for s, wr in shapes if s == "OPEN"), None)
        if open_hand:
            self.wrist_x.append((now, open_hand[0]))
        while self.wrist_x and now - self.wrist_x[0][0] > WAVE_WINDOW:
            self.wrist_x.popleft()
        if self._reversals() >= WAVE_REVERSALS:
            self.wrist_x.clear()
            return "WAVE"

        if any(s == "V" for s, _ in shapes):
            self.v_last = now
            if self.v_armed:
                self.v_since = self.v_since or now
                if now - self.v_since >= V_HOLD_SEC:
                    self.v_since, self.v_armed = None, False
                    return "V"
        elif now - self.v_last > V_REARM_SEC:
            self.v_since, self.v_armed = None, True
        return None

    def _reversals(self):
        xs = [x for _, x in self.wrist_x]
        if len(xs) < 3:
            return 0
        count, ext, dirn = 0, xs[0], 0      # dirn: +1 오른쪽으로 가는 중, -1 왼쪽, 0 아직 모름
        for x in xs[1:]:
            if dirn == 0:
                if abs(x - ext) >= WAVE_MIN_SWING:
                    dirn, ext = (1 if x > ext else -1), x
            elif (x - ext) * dirn > 0:
                ext = x                     # 같은 방향으로 더 감
            elif abs(x - ext) >= WAVE_MIN_SWING:
                count, dirn, ext = count + 1, -dirn, x
        return count

# ── 동작 (시작 위치 기준 pan·tilt 오프셋, 단위 °) ─────────────────────
# Pico 스프링(STIFF 15)이 빠른 움직임을 조금 줄이므로, 실제 크기는 설정값의 약 80~90%
CIRCLE_R, CIRCLE_PERIOD, CIRCLE_TURNS = 15.0, 1.0, 2    # 반지름, 한 바퀴 시간(초), 바퀴 수
NOD_AMP, NOD_PERIOD, NOD_COUNT        = 15.0, 0.6, 2    # 숙이는 각도, 한 번 시간(초), 횟수
SEARCH_PAN,  SEARCH_PAN_PERIOD        = 30.0, 5.0       # 두리번: 좌우 폭, 왕복 시간(초)
SEARCH_TILT, SEARCH_TILT_PERIOD       = 5.0, 3.3        #         위아래 폭 (좌우와 주기를 어긋나게 해 자연스럽게)

ANIM_SEC = {"CIRCLE": CIRCLE_PERIOD * CIRCLE_TURNS, "NOD": NOD_PERIOD * NOD_COUNT}

def _ramp(t, total, edge):
    # 시작·끝에서 크기를 0부터 서서히 키우고 줄여 툭 튀지 않게
    return max(0.0, min(1.0, t / edge, (total - t) / edge))

def anim_offset(kind, t, tilt_down):
    # tilt_down: 틸트 값이 커질 때 카메라가 아래를 보면 +1, 위를 보면 -1 (cam_test의 TILT_DIR)
    if kind == "CIRCLE":
        a = 2 * math.pi * t / CIRCLE_PERIOD
        r = CIRCLE_R * _ramp(t, ANIM_SEC["CIRCLE"], 0.25)
        return r * math.sin(a), r * math.cos(a) * tilt_down
    if kind == "NOD":
        return 0.0, tilt_down * NOD_AMP * (1 - math.cos(2 * math.pi * t / NOD_PERIOD)) / 2
    if kind == "SEARCH":
        r = min(1.0, t / 1.0)
        return (r * SEARCH_PAN * math.sin(2 * math.pi * t / SEARCH_PAN_PERIOD),
                r * SEARCH_TILT * math.sin(2 * math.pi * t / SEARCH_TILT_PERIOD))
    return 0.0, 0.0
