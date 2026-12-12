# behaviors.py — 손 제스처 판별 + 짐벌 동작(애니메이션) 모양
#   손바닥 펴고 좌우로 흔들기(WAVE) → 고개를 원형으로 빙빙(CIRCLE)
#   브이(V) 유지                    → 셔터처럼 콕 끄덕(SHUTTER) + 사진
#   두 검지로 X (두 손)             → 옆으로 고개를 돌려 프라이버시 (control.py의 PRIVACY 모드)
#   얼굴을 놓침                     → 제자리에서 두리번(SEARCH)
#   그 밖: 수줍음(SHY), 딴 데 보기(GLANCE), 맞장구(LISTEN_NOD·DEEP_NOD), /peek(PEEK), /breathe(BREATHE), 예·아니오·고민(YES/NO/THINK)
# 동작은 "시작 위치 기준 오프셋(°)"을 시간 함수로 돌려주고, control.py가 20ms마다 보냄. 크기·속도는 config.py

import math, collections
from config import *

TIP = (8, 12, 16, 20)   # 검지·중지·약지·소지 끝 (MediaPipe 손 관절 번호)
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
    elif ext[0] and not ext[1] and not ext[2] and not ext[3]:
        shape = "POINT"                      # 검지만 폄
    else:
        shape = None
    index = (pts[5], pts[8])                 # 검지 뿌리 → 끝 (X 판별용)
    return shape, (int(wx), int(wy)), index

def _cross(a, b):
    # 선분 a, b가 교차하는지. 끝이 살짝 덜 닿아도 X로 보도록 각 선분을 끝 쪽으로 20% 늘려서 봄
    def ext(p, q):
        return p, (q[0] + (q[0] - p[0]) * 0.2, q[1] + (q[1] - p[1]) * 0.2)
    (p1, p2), (p3, p4) = ext(*a), ext(*b)
    d = lambda o, p, q: (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    return d(p1, p2, p3) * d(p1, p2, p4) < 0 and d(p3, p4, p1) * d(p3, p4, p2) < 0

class GestureDetector:
    def __init__(self):
        self.wrist_x = collections.deque()   # (시각, 손목 x) — 손바닥을 편 동안만
        self.v_since = None
        self.v_last  = 0.0
        self.v_armed = True
        self.x_since = None
        self.x_last  = 0.0
        self.x_armed = True

    def reset(self):
        # 짐벌이 동작(원·끄덕임·두리번) 중일 때: 카메라가 움직여 손이 흔드는 것처럼 보이므로 기록을 버림
        self.wrist_x.clear()
        self.v_since = None

    def update(self, shapes, now, ref_x=None):
        # shapes: [(모양, (손목x, 손목y), 검지 선분), ...] 이번 프레임의 손들. 제스처가 완성되면 "WAVE" / "V" / "X" 반환
        # ref_x: 얼굴 중심 x. 손목 위치를 얼굴 기준으로 재서, 짐벌이 돌아 화면 전체가 움직여도 흔들기로 착각하지 않음
        points = [ix for s, _, ix in shapes if s == "POINT"]
        if len(points) >= 2 and _cross(points[0], points[1]):
            self.x_last = now
            if self.x_armed:
                self.x_since = self.x_since or now
                if now - self.x_since >= X_HOLD_SEC:
                    self.x_since, self.x_armed = None, False
                    return "X"
        elif now - self.x_last > 0.3:          # 한두 프레임 손을 놓쳐도 유지한 것으로 봄
            self.x_since, self.x_armed = None, True

        open_hand = next((wr for s, wr, _ in shapes if s == "OPEN"), None)
        if open_hand and ref_x is not None:     # 얼굴이 안 보이면 기준이 없어 흔들기 판단 안 함
            self.wrist_x.append((now, open_hand[0] - ref_x))
        while self.wrist_x and now - self.wrist_x[0][0] > WAVE_WINDOW:
            self.wrist_x.popleft()
        if self._reversals() >= WAVE_REVERSALS:
            self.wrist_x.clear()
            return "WAVE"

        if any(s == "V" for s, _, _ in shapes):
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

GESTURE_ANIM = {"WAVE": "CIRCLE", "V": "SHUTTER"}   # X는 동작이 아니라 PRIVACY 모드 (control.py)

def _keys():
    # 키프레임 동작: [(시각, 오른쪽°, 아래°), ...] — 짐벌 자신의 오른쪽(=화면 오른쪽)과 아래. 사이는 부드럽게 이음
    br = [(0.0, 0.0, 0.0)]
    for i in range(BREATHE_N):
        t = i * (BREATHE_IN + BREATHE_OUT)
        br += [(t + BREATHE_IN, 0.0, -BREATHE_AMP), (t + BREATHE_IN + BREATHE_OUT, 0.0, 0.0)]
    a = YESNO_AMP
    return {
        "SHUTTER":    [(0, 0, 0), (0.12, 0, SHUTTER_AMP), (0.25, 0, SHUTTER_AMP), (0.45, 0, 0)],
        "SHY":        [(0, 0, 0), (0.6, SHY_PAN, SHY_DOWN), (2.0, SHY_PAN, SHY_DOWN),
                       (2.5, SHY_PAN * 0.5, SHY_DOWN * 0.5), (3.0, SHY_PAN * 0.5, SHY_DOWN * 0.5), (3.6, 0, 0)],
        "GLANCE":     [(0, 0, 0), (0.9, GLANCE_PAN, -GLANCE_UP), (2.4, GLANCE_PAN, -GLANCE_UP), (3.3, 0, 0)],
        "PEEK":       [(0, 0, 0), (0.9, PEEK_PAN, -3), (2.0, PEEK_PAN, -3), (3.2, -PEEK_PAN, -3), (4.3, -PEEK_PAN, -3), (5.2, 0, 0)],
        "LISTEN_NOD": [(0, 0, 0), (0.25, 0, LISTEN_NOD), (0.6, 0, 0)],
        "DEEP_NOD":   [(0, 0, 0), (0.8, 0, DEEP_NOD), (1.4, 0, DEEP_NOD), (2.3, 0, 0)],
        "BREATHE":    br,
        "YES":        [(0, 0, 0), (0.3, 0, a), (0.6, 0, 0), (0.9, 0, a), (1.3, 0, 0)],
        "NO":         [(0, 0, 0), (0.3, a, 0), (0.7, -a, 0), (1.1, a * 0.6, 0), (1.4, 0, 0)],
        "THINK":      [(0, 0, 0), (0.6, 15, -10), (1.6, 15, -10), (1.8, 20, -10), (2.0, 10, -10), (2.2, 20, -10),
                       (2.4, 15, -10), (3.1, 0, 0)],
    }

KEYS     = _keys()
PEEK_SHOTS = (1.7, 4.0)     # /peek: 이 시각(동작 시작 후 초)에 사진을 찍음 — 오른쪽·왼쪽 끝에서 멈춰 있을 때
ANIM_SEC = {"CIRCLE": CIRCLE_PERIOD * CIRCLE_TURNS, **{k: v[-1][0] for k, v in KEYS.items()}}

def _ramp(t, total, edge):
    # 시작·끝에서 크기를 0부터 서서히 키우고 줄여 툭 튀지 않게
    return max(0.0, min(1.0, t / edge, (total - t) / edge))

def ease(e):
    # 0~1 → 0~1, 양 끝에서 천천히 (코사인)
    e = max(0.0, min(1.0, e))
    return (1 - math.cos(math.pi * e)) / 2

def _interp(keys, t):
    for (t0, r0, d0), (t1, r1, d1) in zip(keys, keys[1:]):
        if t <= t1:
            k = ease((t - t0) / max(t1 - t0, 1e-6))
            return r0 + (r1 - r0) * k, d0 + (d1 - d0) * k
    return keys[-1][1], keys[-1][2]

def anim_offset(kind, t, home=(90.0, 90.0), side=1):
    # 동작 시작 t초 뒤의 (pan, tilt) 오프셋(°). side=-1이면 좌우를 뒤집음 (수줍음·딴 데 보기 방향을 무작위로)
    if kind == "CIRCLE":
        a = 2 * math.pi * t / CIRCLE_PERIOD
        r = CIRCLE_R * _ramp(t, ANIM_SEC["CIRCLE"], 0.25)
        return r * math.sin(a), r * math.cos(a) * TILT_DIR
    if kind in KEYS:
        right, down = _interp(KEYS[kind], t)
        return PAN_DIR * side * right, TILT_DIR * down
    if kind == "SEARCH":
        r = min(1.0, t / 1.0)
        return (r * SEARCH_PAN * math.sin(2 * math.pi * t / SEARCH_PAN_PERIOD),
                r * SEARCH_TILT * math.sin(2 * math.pi * t / SEARCH_TILT_PERIOD))
    return 0.0, 0.0

def privacy_offset(e, t, home):
    # 프라이버시: 짐벌 자신의 오른쪽 끝(Pan 한계에서 5° 안쪽)으로 돌리고 살짝 고개를 든 채, 아주 천천히 조금씩 움직임
    # e: 0(정면)~1(완전히 돌아봄). control.py가 LOOKAWAY_TURN초에 걸쳐 0↔1로 바꿈
    right = (PAN_MIN if PAN_DIR < 0 else PAN_MAX) - PAN_DIR * 5
    e = ease(e)
    sway = 2.0 * math.sin(2 * math.pi * t / 7.0)
    return (right - home[0]) * e - PAN_DIR * sway * e, -TILT_DIR * LOOKAWAY_UP * e
