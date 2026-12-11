# control.py — 짐벌 제어 루프 (20ms마다)
#   1) Pico와 똑같은 스프링 계산으로 짐벌이 지금 어디를 보는지 추정해 기록 (SpringModel)
#   2) 모드 결정: 제스처 → ANIM, 얼굴 놓침 → SEARCH, 그 밖 → TRACK
#      얼굴이 화면 가장자리로 나가 사라지면, 두리번 전에 먼저 나간 쪽으로 더 돌려 봄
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
    track_t   = 0.0     # 마지막으로 얼굴 위치를 목표에 반영한 시각 (TRACK_INTERVAL)
    anim      = None    # (동작 종류, 시작 시각, 시작 위치)
    look_home = (90.0, 90.0)   # 마지막으로 얼굴을 따라가던 위치. 두리번은 항상 여기를 중심으로 (끊겼다 붙을 때마다 중심이 밀리지 않게)
    anim_end  = 0.0
    followed  = None    # 가장자리로 나간 얼굴을 따라간 감지의 프레임 시각 (한 번만 따라감)
    taken_evt = 0.0
    last      = time.time()
    log = open(TRACK_LOG, "w", buffering=1) if TRACK_LOG else None
    if log:
        log.write("t,mode,model_pan,tgt_pan,face_dx,face_t,applied,p0,err_deg\n")
    while True:
        applied, p0, ex = 0, "", ""
        time.sleep(MODEL_TICK)
        now = time.time()
        dt, last = min(now - last, 0.1), now
        m_pan.step(st.pan, dt)
        m_tilt.step(st.tilt, dt)
        hist.append((now, m_pan.pos, m_tilt.pos))

        face   = st.face
        # 카메라나 Pico가 없으면(끊김) 아무 동작도 하지 않음.
        # Pico 없이 추적하면 화면 속 얼굴이 안 움직이니 목표가 한계(20/160, 30/150)까지 밀려 버림
        cam_ok = bool(st.cam_name) and pico.ser is not None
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
                if not cam_ok:
                    set_pose(home, (0, 0))   # 카메라가 끊기면 두리번 중이던 자리에 멈추지 말고 중심으로
                st.mode = "TRACK"
            else:
                set_pose(home, anim_offset("SEARCH", now - t0))

        # 3) 추적. 얼굴을 SEARCH_AFTER초 못 보면 두리번 시작
        if st.mode == "TRACK" and TRACKING and cam_ok:
            if fresh and now - track_t < TRACK_INTERVAL:
                pass                                       # 간격이 안 됨: 짐벌이 지난 목표에 도착하길 기다림
            elif fresh:
                used, track_t, applied = face[2], now, 1
                dx, dy, t_frame = face
                p0, t0 = pose_at(hist, t_frame - CAM_LAT)   # 그 프레임이 찍히던 순간의 짐벌 각도
                ex, ey = dx / W * HFOV_DEG, dy / H * VFOV_DEG
                # 가운데 영역(DEADZONE_FRAC) 안이면 움직이지 않음 — 가까운 얼굴의 상자 떨림에 반응하지 않고, 시야를 넓게 씀
                if abs(ex) > DEADZONE_DEG and abs(dx) > DEADZONE_FRAC * W / 2:
                    st.pan = clamp(p0 + PAN_DIR * TRACK_K * ex, PAN_MIN, PAN_MAX)
                if abs(ey) > DEADZONE_DEG and abs(dy) > DEADZONE_FRAC * H / 2:
                    st.tilt = clamp(t0 + TILT_DIR * TRACK_K * ey, TILT_MIN, TILT_MAX)
                look_home = (st.pan, st.tilt)
            elif face and face[2] != followed and now - face[2] > EXIT_AFTER and \
                    (abs(face[0]) > EXIT_FRAC * W / 2 or abs(face[1]) > EXIT_FRAC * H / 2):
                # 얼굴이 가장자리에서 사라짐 → 나간 쪽으로 조금 더 돌려서 찾음. 두리번도 그 자리를 중심으로
                dx, dy, t_frame = face
                followed = t_frame
                p0, t0 = pose_at(hist, t_frame - CAM_LAT)
                if abs(dx) > EXIT_FRAC * W / 2:
                    st.pan = clamp(p0 + PAN_DIR * (1 if dx > 0 else -1) * EXIT_FOLLOW_FOV * HFOV_DEG, PAN_MIN, PAN_MAX)
                if abs(dy) > EXIT_FRAC * H / 2:
                    st.tilt = clamp(t0 + TILT_DIR * (1 if dy > 0 else -1) * EXIT_FOLLOW_FOV * VFOV_DEG, TILT_MIN, TILT_MAX)
                look_home = (st.pan, st.tilt)
                print(f"얼굴이 가장자리로 나감 (dx {dx:+d}, dy {dy:+d}) → 그쪽으로 따라감: pan {st.pan:.0f}, tilt {st.tilt:.0f}")
            elif now - (face[2] if face else 0.0) > SEARCH_AFTER and now - anim_end > SEARCH_AFTER \
                    and now - st.hand_t > HAND_HOLDS_SEARCH:
                anim = ("SEARCH", now, look_home)
                st.mode = "SEARCH"

        cmd = (round(st.pan, 1), round(st.tilt, 1))
        # 끊긴 동안은 목표가 그대로여도 계속 send()를 불러 재연결을 시도 (send()가 2초 간격으로 제한)
        if (cmd != sent or pico.ser is None) and pico.send(*cmd):
            sent = cmd
        if log:
            fdx, ft = (face[0], f"{face[2]:.3f}") if face else ("", "")
            log.write(f"{now:.3f},{st.mode},{m_pan.pos:.2f},{st.pan:.2f},{fdx},{ft},{applied},{p0 if p0 == '' else f'{p0:.2f}'},{ex if ex == '' else f'{ex:.2f}'}\n")
