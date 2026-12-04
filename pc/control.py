# control.py — 짐벌 제어 루프 (20ms마다)
#   1) Pico와 똑같은 스프링 계산으로 짐벌이 지금 어디를 보는지 추정해 기록 (SpringModel)
#   2) 모드 결정: 제스처 → ANIM, 얼굴 놓침 → SEARCH, 그 밖 → TRACK
#   3) 목표 각도를 Pico로 전송
# 지연 보정: 추적 목표 = "얼굴이 찍힌 순간의 짐벌 각도 + 오차 × TRACK_K"
#           → 카메라·처리 지연이 있어도 같은 오차를 두 번 세지 않아 빠르게 움직여도 목표를 지나치지 않음

import time, collections
from config import *
from behaviors import anim_offset, ANIM_SEC, GESTURE_ANIM

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

class SpringModel:
    # pico/main.py의 Axis.step과 같은 계산 (임계 감쇠 스프링 + 속도·가속도 제한)
    def __init__(self):
        self.pos, self.vel = 90.0, 0.0

    def step(self, tgt, dt):
        acc = SPRING_STIFF * SPRING_STIFF * (tgt - self.pos) - 2 * SPRING_STIFF * self.vel
        acc = clamp(acc, -SPRING_AMAX, SPRING_AMAX)
        self.vel = clamp(self.vel + acc * dt, -SPRING_VMAX, SPRING_VMAX)
        self.pos += self.vel * dt

def pose_at(hist, t):
    # 기록 중 시각 t 직전의 (pan, tilt) 추정값
    for ht, p, tl in reversed(hist):
        if ht <= t:
            return p, tl
    return hist[0][1], hist[0][2]

def control_loop(st, pico):
    def set_pose(home, off):
        st.pan  = clamp(home[0] + off[0], PAN_MIN, PAN_MAX)
        st.tilt = clamp(home[1] + off[1], TILT_MIN, TILT_MAX)

    m_pan, m_tilt = SpringModel(), SpringModel()
    hist      = collections.deque(maxlen=int(3.0 / MODEL_TICK))   # 최근 3초 (시각, pan, tilt) 추정값
    sent      = None
    used      = None    # 이미 반영한 얼굴 감지의 프레임 시각
    anim      = None    # (동작 종류, 시작 시각, 시작 위치)
    anim_end  = 0.0
    taken_evt = 0.0
    last      = time.time()
    while True:
        time.sleep(MODEL_TICK)
        now = time.time()
        dt, last = min(now - last, 0.1), now
        m_pan.step(st.pan, dt)
        m_tilt.step(st.tilt, dt)
        hist.append((now, m_pan.pos, m_tilt.pos))

        face   = st.face
        cam_ok = bool(st.cam_name)    # 카메라가 없으면(끊김) 아무 동작도 하지 않음
        fresh  = face is not None and face[2] != used and now - face[2] <= FACE_MAX_AGE

        # 1) 제스처 → 하던 일(추적·두리번)을 멈추고 동작. 끝나면 시작 위치로 돌아와 추적
        evt = st.gesture
        if evt and evt[1] > max(taken_evt, anim_end) and st.mode != "ANIM" \
                and now - anim_end > GESTURE_COOLDOWN and cam_ok:
            taken_evt = evt[1]
            anim = (GESTURE_ANIM[evt[0]], now, (st.pan, st.tilt))
            st.mode = "ANIM"
            print(f"동작 시작: {anim[0]}")

        if st.mode == "ANIM":
            kind, t0, home = anim
            if now - t0 >= ANIM_SEC[kind]:
                set_pose(home, (0, 0))
                st.mode, anim_end = "TRACK", now
            else:
                set_pose(home, anim_offset(kind, now - t0))

        # 2) 두리번 중 얼굴이 잡히면 바로 추적으로
        elif st.mode == "SEARCH":
            _, t0, home = anim
            if fresh or not cam_ok:
                st.mode = "TRACK"
            else:
                set_pose(home, anim_offset("SEARCH", now - t0))

        # 3) 추적. 얼굴을 SEARCH_AFTER초 못 보면 두리번 시작
        if st.mode == "TRACK" and TRACKING and cam_ok:
            if fresh:
                used = face[2]
                dx, dy, t_frame = face
                p0, t0 = pose_at(hist, t_frame - CAM_LAT)   # 그 프레임이 찍히던 순간의 짐벌 각도
                ex, ey = dx / W * HFOV_DEG, dy / H * VFOV_DEG
                if abs(ex) > DEADZONE_DEG:
                    st.pan = clamp(p0 + PAN_DIR * TRACK_K * ex, PAN_MIN, PAN_MAX)
                if abs(ey) > DEADZONE_DEG:
                    st.tilt = clamp(t0 + TILT_DIR * TRACK_K * ey, TILT_MIN, TILT_MAX)
            elif now - (face[2] if face else 0.0) > SEARCH_AFTER and now - anim_end > SEARCH_AFTER \
                    and now - st.hand_t > HAND_HOLDS_SEARCH:
                anim = ("SEARCH", now, (st.pan, st.tilt))
                st.mode = "SEARCH"

        cmd = (round(st.pan, 1), round(st.tilt, 1))
        if cmd != sent and pico.send(*cmd):
            sent = cmd
