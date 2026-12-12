# control.py — 짐벌 제어 루프 (20ms마다)
#   1) Pico와 똑같은 스프링 계산으로 짐벌이 지금 어디를 보는지 추정해 기록 (SpringModel)
#   2) 모드 결정
#      TRACK   얼굴 추적. 그 위에 성격을 얹음: 눈을 오래 마주치면 수줍게 돌림(SHY), 가끔 딴 데 보기(GLANCE),
#              말하면 맞장구 끄덕(LISTEN_NOD), 이야기가 끝나면 깊게 끄덕(DEEP_NOD)
#      ANIM    제스처·요청 동작 (behaviors.py)
#      SEARCH  얼굴을 놓치면 두리번. 얼굴이 화면 가장자리로 나갔으면 먼저 그쪽으로 더 돌려 봄
#      AWAY    두리번해도 AWAY_WAIT초 못 찾으면 고개를 떨굼. 5~10분마다(또는 목소리가 들리면) 고개를 들어 확인, 돌아오면 원 그리며 반김
#      PRIVACY X 제스처·/privacy: 옆으로 고개를 돌리고 PRIVACY_SEC초 동안 안 봄
#   3) 목표 각도를 Pico로 전송
# 지연 보정: 추적 목표 = "얼굴이 찍힌 순간의 짐벌 각도 + 오차 × TRACK_K"
#           → 카메라·처리 지연이 있어도 같은 오차를 두 번 세지 않아 빠르게 움직여도 목표를 지나치지 않음

import time, collections, random
from config import *
from behaviors import anim_offset, privacy_offset, ease, ANIM_SEC, GESTURE_ANIM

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

def control_loop(st, pico, on_event=None):
    on_event = on_event or (lambda event, detail="": None)   # lifelog 기록 (Situation.log_event)
    droop = 0.0         # 고개 떨굼 정도 0~1 (AWAY일 때 1로, 그 밖엔 0으로 천천히)

    def set_pose(home, off):
        st.pan  = clamp(home[0] + off[0], PAN_MIN, PAN_MAX)
        st.tilt = clamp(home[1] + off[1] + TILT_DIR * DROOP_DEG * ease(droop), TILT_MIN, TILT_MAX)

    def start(kind, home=None, side=1):
        nonlocal anim, idle_next
        anim = (kind, now, home or (st.pan, st.tilt), side)
        st.mode, st.anim_kind = "ANIM", kind
        idle_next = now + random.uniform(IDLE_MIN, IDLE_MAX)
        print(f"동작 시작: {kind}")

    def go_away():
        nonlocal next_check, checking
        st.mode, checking = "AWAY", False
        next_check = now + random.uniform(AWAY_CHECK_MIN, AWAY_CHECK_MAX) * 60

    m_pan, m_tilt = SpringModel(), SpringModel()
    hist      = collections.deque(maxlen=int(3.0 / MODEL_TICK))   # 최근 3초 (시각, pan, tilt) 추정값
    sent      = None
    used      = None    # 이미 반영한 얼굴 감지의 프레임 시각
    track_t   = 0.0     # 마지막으로 얼굴 위치를 목표에 반영한 시각 (TRACK_INTERVAL)
    anim      = None    # (동작 종류, 시작 시각, 시작 위치, 좌우 방향)
    look_home = (90.0, 90.0)   # 마지막으로 얼굴을 따라가던 위치. 두리번은 항상 여기를 중심으로 (끊겼다 붙을 때마다 중심이 밀리지 않게)
    anim_end  = 0.0
    followed  = None    # 가장자리로 나간 얼굴을 따라간 감지의 프레임 시각 (한 번만 따라감)
    taken_evt = 0.0
    taken_req = 0.0
    priv, priv_home = 0.0, (90.0, 90.0)   # 프라이버시로 돌아본 정도 0~1, 돌기 시작한 위치
    checking  = False   # AWAY 중 고개를 들어 확인하는 두리번인지
    next_check = 0.0
    voice_check = 0.0   # 목소리가 들려 확인한 마지막 시각
    stare_since, shy_next, last_nod = None, 0.0, 0.0
    now = last = time.time()
    idle_next = now + random.uniform(IDLE_MIN, IDLE_MAX)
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
        privacy = now < st.privacy_until
        droop = clamp(droop + (dt if st.mode == "AWAY" else -dt) / DROOP_TURN, 0.0, 1.0)

        # 1) 제스처 → 하던 일(추적·두리번)을 멈추고 동작. 끝나면 시작 위치로 돌아와 추적. X는 프라이버시
        evt = st.gesture
        if evt and evt[1] > max(taken_evt, anim_end) and st.mode == "TRACK" \
                and now - anim_end > GESTURE_COOLDOWN and cam_ok:
            taken_evt = evt[1]
            if evt[0] == "X":
                st.privacy_until, privacy = now + PRIVACY_SEC, True
                on_event("PRIVACY", f"{int(PRIVACY_SEC)}s")
            else:
                start(GESTURE_ANIM[evt[0]])
        # 텔레그램 등에서 요청한 동작 (/peek, /breathe, /water …). 프라이버시·다른 동작 중이면 무시
        req = st.request
        if req and req[1] > taken_req:
            taken_req = req[1]
            if st.mode in ("TRACK", "SEARCH", "AWAY") and not privacy:
                start(req[0], look_home if st.mode != "TRACK" else None)

        # 2) 프라이버시: 옆으로 천천히 돌아보고, 끝나면 천천히 돌아옴
        if privacy and st.mode in ("TRACK", "SEARCH", "AWAY"):
            st.mode, priv_home = "PRIVACY", (st.pan, st.tilt)
        if st.mode == "PRIVACY":
            priv = clamp(priv + (dt if privacy else -dt) / LOOKAWAY_TURN, 0.0, 1.0)
            if not privacy and priv <= 0:
                set_pose(priv_home, (0, 0))
                st.mode, anim_end = "TRACK", now
            else:
                set_pose(priv_home, privacy_offset(priv, now, priv_home))

        elif st.mode == "ANIM":
            kind, t0, home, side = anim
            if now - t0 >= ANIM_SEC[kind]:
                set_pose(home, (0, 0))
                st.mode, st.anim_kind, anim_end = "TRACK", None, now
            else:
                set_pose(home, anim_offset(kind, now - t0, home, side))

        # 3) 두리번 중 얼굴이 잡히면 추적으로 (떨궜다가 확인하던 중이면 원 그리며 반김)
        elif st.mode == "SEARCH":
            _, t0, home, _ = anim
            if fresh and checking:
                checking = False
                start("CIRCLE", home)
                on_event("GREET")
            elif fresh or not cam_ok:
                if not cam_ok:
                    set_pose(home, (0, 0))   # 카메라가 끊기면 두리번 중이던 자리에 멈추지 말고 중심으로
                st.mode, checking = "TRACK", False
            elif now - t0 > (AWAY_CHECK_SEC if checking else AWAY_WAIT):
                go_away()                    # 못 찾음 → 고개를 떨구고 기다림
                print("못 찾음 → 고개 떨구고 기다림")
            else:
                set_pose(home, anim_offset("SEARCH", now - t0))

        # 4) 고개 떨군 채 기다림. 가끔(또는 목소리가 들리면) 고개를 들어 확인
        elif st.mode == "AWAY":
            home = look_home
            if fresh:
                start("CIRCLE", home)
                on_event("GREET")
            elif not cam_ok:
                st.mode = "TRACK"
            elif now >= next_check or (st.speaking and now - voice_check > 30):
                voice_check = now if st.speaking else voice_check
                anim, checking, st.mode = ("SEARCH", now, home, 1), True, "SEARCH"
            else:
                set_pose(home, (0, 0))

        # 5) 추적. 얼굴을 SEARCH_AFTER초 못 보면 두리번 시작
        if st.mode == "TRACK" and TRACKING and cam_ok:
            droop = 0.0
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
                anim, checking = ("SEARCH", now, look_home, 1), False
                st.mode = "SEARCH"

            # 6) 성격 — 얼굴이 보이는 동안만
            seen = face is not None and now - face[2] < 1.0
            stare_since = (stare_since or now) if seen and st.eye_contact and not st.talk else None
            ve = st.voice_evt
            if st.mode != "TRACK" or not seen or now - anim_end < 0.5:
                pass
            elif ve and now - ve[1] < 0.5 and (LISTEN_ALWAYS or st.talk):
                st.voice_evt = None
                if ve[0] == "END":
                    start("DEEP_NOD")
                elif now - last_nod > LISTEN_NOD_GAP:
                    start("LISTEN_NOD")
                    last_nod = now
            elif stare_since and now - stare_since >= SHY_STARE_SEC and now >= shy_next:
                start("SHY", side=random.choice((-1, 1)))
                shy_next, stare_since = now + SHY_COOLDOWN, None
            elif now >= idle_next and not st.speaking and not st.talk:
                start("GLANCE", side=random.choice((-1, 1)))

        cmd = (round(st.pan, 1), round(st.tilt, 1))
        # 끊긴 동안은 목표가 그대로여도 계속 send()를 불러 재연결을 시도 (send()가 2초 간격으로 제한)
        if (cmd != sent or pico.ser is None) and pico.send(*cmd):
            sent = cmd
        if log:
            fdx, ft = (face[0], f"{face[2]:.3f}") if face else ("", "")
            log.write(f"{now:.3f},{st.mode},{m_pan.pos:.2f},{st.pan:.2f},{fdx},{ft},{applied},{p0 if p0 == '' else f'{p0:.2f}'},{ex if ex == '' else f'{ex:.2f}'}\n")
