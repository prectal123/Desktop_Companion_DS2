# cam_test.py — 웹캠 라이브 뷰 + 얼굴/손 인식 + 얼굴 추적 짐벌 제어 (브라우저 스트리밍)
# 실행: python cam_test.py
# 브라우저: http://localhost:5001   상태: http://localhost:5001/status
# PREFER_CAM: 이름에 이 문자열이 들어간 카메라를 우선 사용, 없으면 다른 카메라로 대체했다가 돌아오면 다시 전환

import cv2, os, sys, time, threading, subprocess, collections
import numpy as np
import serial, serial.tools.list_ports
from datetime import datetime
from flask import Flask, Response, jsonify
import mediapipe as mp
from camera_worker import list_cameras
from behaviors import hand_shape, GestureDetector, anim_offset, ANIM_SEC

PREFER_CAM = os.environ.get("PREFER_CAM", "WEBCAM")   # 테스트용: PREFER_CAM=FaceTime python cam_test.py
W, H       = 640, 480
SAVE_DIR   = "test_shots"
MODEL_PATH = os.path.join(os.path.dirname(__file__), "yunet.onnx")

# ── 얼굴 추적 ─────────────────────────────────────────────────────────
TRACKING     = True
SERIAL_PORT  = None     # None이면 Raspberry Pi 제조사 ID(2E8A) 포트 자동 탐지
BAUD         = 115200
FACE_MAX_AGE = 0.5      # 이보다 오래된 얼굴 감지는 무시(초)
HFOV_DEG     = 70.0     # 웹캠 가로 화각(대략) — 픽셀 오차를 각도로 바꿀 때 사용
VFOV_DEG     = 52.0     # 웹캠 세로 화각(대략)
# 지연 보정: PC가 Pico와 같은 스프링 계산으로 짐벌 각도를 추정해 기록해 두고,
# 얼굴이 찍힌 순간의 각도 + 오차 × TRACK_K 를 목표로 보냄 → 지연이 있어도 같은 오차를 두 번 세지 않음
TRACK_K      = 0.8      # 찍힌 순간 오차 중 한 번에 보정할 비율. 1에 가까울수록 빠르지만 화각·지연 추정이 틀리면 지나침
CAM_LAT      = 0.1      # 카메라가 찍은 순간부터 PC에 프레임이 도착하기까지 걸리는 시간(대략, 초)
MODEL_TICK   = 0.02     # 짐벌 모델 계산 주기(초) — Pico TICK_MS와 같게
SPRING_STIFF = 15.0     # ↓ 세 값은 Pico main.py의 STIFF, V_MAX, A_MAX와 반드시 같게
SPRING_VMAX  = 300.0
SPRING_AMAX  = 3000.0
FACE_EVERY   = 1        # 얼굴 감지를 몇 프레임마다 할지. 1이면 매 프레임 (지연 최소)
DEADZONE_DEG = 2.0      # 이보다 작은 오차는 무시
PAN_DIR      = -1       # 얼굴 반대쪽으로 움직이면 부호를 바꿀 것 (실기 테스트로 -1 확인)
TILT_DIR     = 1        # 12/1 실기 테스트에서 반대로 움직여 -1 → 1 (서보 장착 방향이 바뀌었으면 다시 확인)
# ── 동작 모드 (behaviors.py) ── TRACK: 얼굴 추적 / ANIM: 제스처 동작 중 / SEARCH: 얼굴 찾아 두리번
SEARCH_AFTER     = 2.0  # 얼굴을 이만큼 못 보면 두리번 시작(초)
HAND_HOLDS_SEARCH = 1.0 # 손이 최근 이만큼 안에 보였으면 두리번하지 않음 (손에 얼굴이 가렸을 수 있음)
GESTURE_COOLDOWN = 1.0  # 동작이 끝난 뒤 이만큼은 새 제스처 무시(초)
PAN_MIN, PAN_MAX   = 20, 160    # Pico main.py 제한과 동일하게
TILT_MIN, TILT_MAX = 30, 150

os.makedirs(SAVE_DIR, exist_ok=True)

app  = Flask(__name__)
lock = threading.Lock()

# ── 얼굴 인식: YuNet ─────────────────────────────────────────────────
face_det = cv2.FaceDetectorYN.create(
    MODEL_PATH, "", (W, H),
    score_threshold=0.6,
    nms_threshold=0.3,
    top_k=5
)

# ── 손 인식: MediaPipe Hands ─────────────────────────────────────────
mp_hands   = mp.solutions.hands
mp_drawing = mp.solutions.drawing_utils
hands_det  = mp_hands.Hands(
    static_image_mode=False,
    max_num_hands=2,
    min_detection_confidence=0.6,
    min_tracking_confidence=0.5
)

HOLD_SEC      = 1.5   # 마지막 감지 후 YES를 유지할 시간(초)
OPEN_GRACE    = 6.0   # 워커를 띄운 뒤 첫 프레임을 기다리는 시간(초) — 파이썬 기동+카메라 열기 포함
LOST_SEC      = 0.5   # 영상이 들어오다가 이만큼 프레임이 없으면 끊긴 것으로 봄(초)
PREFER_CHECK  = 2.0   # 대체 카메라 사용 중일 때 선호 카메라 복귀 확인 주기(초)
RETRY_DELAY   = 0.5   # 끊김 후 USB가 안정되길 기다렸다 재연결(초)
WORKER        = os.path.join(os.path.dirname(os.path.abspath(__file__)), "camera_worker.py")

class CamReader:
    # 카메라는 camera_worker.py 자식 프로세스가 읽음. 끊기면 프로세스째 죽이고 새로 띄움
    def __init__(self):
        self.proc = subprocess.Popen([sys.executable, WORKER, PREFER_CAM, str(W), str(H)],
                                     stdout=subprocess.PIPE)
        self.name           = ""
        self.frame, self.t  = None, 0.0
        self.opened_at      = time.time()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        line = self.proc.stdout.readline()
        if not line:
            return
        self.name = line.decode(errors="ignore").strip()
        print(f"카메라 연결: {self.name}")
        size = W * H * 3
        while True:
            buf = self.proc.stdout.read(size)
            if buf is None or len(buf) < size:
                return
            self.frame, self.t = np.frombuffer(buf, np.uint8).reshape(H, W, 3), time.time()

    def stale(self):
        if self.proc.poll() is not None:
            return True
        if self.t == 0.0:
            return time.time() - self.opened_at > OPEN_GRACE
        return time.time() - self.t > LOST_SEC

    def close(self):
        self.proc.kill()
        self.proc.wait()

class PicoLink:
    # USB가 흔들려 끊겨도 다음 전송 때 다시 연결 시도
    def __init__(self):
        self.ser, self.status, self.next_try = None, "미연결", 0.0

    def _connect(self):
        port = SERIAL_PORT or next((p.device for p in serial.tools.list_ports.comports()
                                    if p.vid == 0x2E8A), None)
        if not port:
            self.status = "Pico 없음"
            return
        try:
            self.ser = serial.Serial(port, BAUD, timeout=0.1, write_timeout=0.2)
            self.status = f"연결: {port}"
            print(f"Pico {self.status}")
        except Exception as e:
            self.ser, self.status = None, f"열기 실패: {e}"

    def send(self, p, t):
        if self.ser is None:
            if time.time() < self.next_try:
                return False
            self.next_try = time.time() + 2.0
            self._connect()
            if self.ser is None:
                return False
        try:
            self.ser.write(f"P{p:.1f},T{t:.1f}\n".encode())
            return True
        except Exception as e:
            print(f"Pico 전송 실패: {e} — 재연결 예정")
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser, self.status = None, "끊김"
            return False

pico      = PicoLink()
pan_cmd   = 90.0
tilt_cmd  = 90.0
face_vec  = None        # (dx, dy, 감지 시각) — 가장 큰 얼굴 중심의 화면 중앙 기준 벡터
gesture_evt = None      # (제스처, 시각) — capture_loop가 기록, track_loop가 가져감
hand_seen_t = 0.0       # 손이 마지막으로 보인 시각
mode      = "TRACK"

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

class SpringModel:
    # Pico main.py의 Axis.step과 같은 계산 — 실제 짐벌이 지금 어디쯤 있는지 PC에서 추정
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

def set_pose(home, off):
    global pan_cmd, tilt_cmd
    pan_cmd  = clamp(home[0] + off[0], PAN_MIN, PAN_MAX)
    tilt_cmd = clamp(home[1] + off[1], TILT_MIN, TILT_MAX)

def track_loop():
    global pan_cmd, tilt_cmd, mode
    m_pan, m_tilt = SpringModel(), SpringModel()
    hist      = collections.deque(maxlen=int(3.0 / MODEL_TICK))   # 최근 3초 각도 기록
    sent_cmd  = None
    used      = None    # 이미 반영한 얼굴 감지(프레임 시각)
    last      = time.time()
    anim      = None    # (동작 종류, 시작 시각, 시작 위치)
    anim_end  = 0.0
    taken_evt = 0.0
    while True:
        time.sleep(MODEL_TICK)
        now  = time.time()
        dt   = min(now - last, 0.1)
        last = now
        m_pan.step(pan_cmd, dt)
        m_tilt.step(tilt_cmd, dt)
        hist.append((now, m_pan.pos, m_tilt.pos))

        fv     = face_vec
        # 대체 카메라(내장)는 짐벌에 달려 있지 않음 → 웹캠이 붙어 있을 때만 움직임
        cam_ok = PREFER_CAM.lower() in cam_name.lower()
        fresh  = fv is not None and fv[2] != used and now - fv[2] <= FACE_MAX_AGE

        # 1) 제스처 → 하던 일(추적·두리번)을 멈추고 동작 시작. 끝나면 시작 위치로 돌아옴
        evt = gesture_evt
        if evt and evt[1] > max(taken_evt, anim_end) and mode != "ANIM" \
                and now - anim_end > GESTURE_COOLDOWN and cam_ok:
            taken_evt = evt[1]
            anim = ("CIRCLE" if evt[0] == "WAVE" else "NOD", now, (pan_cmd, tilt_cmd))
            mode = "ANIM"
            print(f"동작 시작: {anim[0]}")

        if mode == "ANIM":
            kind, t0, home = anim
            if now - t0 >= ANIM_SEC[kind]:
                set_pose(home, (0, 0))
                mode, anim_end = "TRACK", now
            else:
                set_pose(home, anim_offset(kind, now - t0, TILT_DIR))

        # 2) 두리번 중 얼굴이 잡히면 바로 추적으로
        elif mode == "SEARCH":
            kind, t0, home = anim
            if fresh or not cam_ok:
                mode = "TRACK"
            else:
                set_pose(home, anim_offset("SEARCH", now - t0, TILT_DIR))

        # 3) 추적: 얼굴이 찍힌 순간의 각도 + 오차 × TRACK_K
        if mode == "TRACK" and TRACKING and cam_ok:
            if fresh:
                used = fv[2]
                dx, dy, t_frame = fv
                p0, t0 = pose_at(hist, t_frame - CAM_LAT)   # 그 프레임이 찍히던 순간의 짐벌 각도
                ex = dx / W * HFOV_DEG
                ey = dy / H * VFOV_DEG
                if abs(ex) > DEADZONE_DEG:
                    pan_cmd = clamp(p0 + PAN_DIR * TRACK_K * ex, PAN_MIN, PAN_MAX)
                if abs(ey) > DEADZONE_DEG:
                    tilt_cmd = clamp(t0 + TILT_DIR * TRACK_K * ey, TILT_MIN, TILT_MAX)
            elif now - (fv[2] if fv else 0.0) > SEARCH_AFTER and now - anim_end > SEARCH_AFTER \
                    and now - hand_seen_t > HAND_HOLDS_SEARCH:
                anim = ("SEARCH", now, (pan_cmd, tilt_cmd))
                mode = "SEARCH"

        cmd = (round(pan_cmd, 1), round(tilt_cmd, 1))
        if cmd != sent_cmd and pico.send(*cmd):
            sent_cmd = cmd

cx, cy       = W // 2, H // 2
latest_frame = None
cam_name     = ""

def capture_loop():
    global latest_frame, cam_name, face_vec, gesture_evt, hand_seen_t
    gestures       = GestureDetector()
    reader         = None
    last_t         = 0.0
    faces          = []
    frame_cnt      = 0
    face_last_seen = 0.0
    hand_last_seen = 0.0
    last_pref_chk  = time.time()

    while True:
        if reader is None:
            reader, last_t = CamReader(), 0.0

        if reader.stale():
            if reader.name:   # 웹캠을 기다리는 동안의 연속 실패는 출력하지 않음
                print(f"카메라 끊김: {reader.name} — 재연결")
            reader.close()
            reader = None
            time.sleep(RETRY_DELAY)
            continue

        cam_name = reader.name
        if reader.name and PREFER_CAM.lower() not in reader.name.lower() \
                and time.time() - last_pref_chk > PREFER_CHECK:
            last_pref_chk = time.time()
            if any(PREFER_CAM.lower() in n.lower() for n in list_cameras()):
                print("선호 카메라 복귀 — 전환")
                reader.close()
                reader = None
                continue

        if reader.t == last_t:
            time.sleep(0.005)
            continue
        last_t = reader.t
        frame  = reader.frame.copy()

        if frame.shape[1] != W or frame.shape[0] != H:
            frame = cv2.resize(frame, (W, H))
        frame_cnt += 1

        # ── 얼굴 인식 (FACE_EVERY 프레임마다) ─────────────────────────
        if frame_cnt % FACE_EVERY == 0:
            face_det.setInputSize((frame.shape[1], frame.shape[0]))
            _, raw = face_det.detect(frame)
            faces = []
            if raw is not None:
                for f in raw:
                    faces.append((int(f[0]), int(f[1]), int(f[2]), int(f[3])))
            if faces:
                face_last_seen = time.time()
                x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
                face_vec = (x + w//2 - cx, y + h//2 - cy, last_t)   # 시각은 프레임 도착 시각(지연 보정용)

        for (x, y, w, h) in faces:
            fx, fy = x + w//2, y + h//2
            cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 220, 0), 2)
            cv2.circle(frame, (fx, fy), 5, (0, 220, 0), -1)
            cv2.arrowedLine(frame, (cx, cy), (fx, fy), (0, 180, 255), 2, tipLength=0.2)
            cv2.putText(frame, f"dx={fx-cx:+d} dy={fy-cy:+d}",
                        (x, y-8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,220,0), 1)

        # ── 손 인식 + 제스처 (MediaPipe, 2프레임마다) ────────────────
        if frame_cnt % 2 == 0:
            rgb    = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = hands_det.process(rgb)
            shapes = []

            if result.multi_hand_landmarks:
                hand_last_seen = hand_seen_t = time.time()
                for hand_lm in result.multi_hand_landmarks:
                    mp_drawing.draw_landmarks(
                        frame, hand_lm, mp_hands.HAND_CONNECTIONS,
                        mp_drawing.DrawingSpec(color=(255, 180, 0), thickness=2, circle_radius=3),
                        mp_drawing.DrawingSpec(color=(255, 220, 0), thickness=2)
                    )
                    shape, (hx, hy) = hand_shape(hand_lm, W, H)
                    shapes.append((shape, (hx, hy)))
                    cv2.putText(frame, shape or "HAND", (hx, hy - 10),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 180, 0), 1)

            g = gestures.update(shapes, time.time())
            if g:
                gesture_evt = (g, time.time())
                print(f"제스처: {g}")

        # ── HUD ───────────────────────────────────────────────────────
        cv2.line(frame, (cx-20, cy), (cx+20, cy), (180,180,180), 1)
        cv2.line(frame, (cx, cy-20), (cx, cy+20), (180,180,180), 1)
        now = time.time()
        face_hud = "YES" if now - face_last_seen < HOLD_SEC else "NO "
        hand_hud = "YES" if now - hand_last_seen < HOLD_SEC else "NO "
        cv2.putText(frame, f"Face: {face_hud}  Hand: {hand_hud}",
                    (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200,200,200), 1)
        cv2.putText(frame, f"Mode: {mode}", (W - 150, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    {"TRACK": (0, 220, 0), "ANIM": (255, 120, 255), "SEARCH": (0, 200, 255)}.get(mode), 2)
        cv2.putText(frame, f"Pan: {pan_cmd:.0f}  Tilt: {tilt_cmd:.0f}  Pico: {'OK' if pico.ser else '--'}",
                    (10, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,200,220), 1)
        cv2.putText(frame, cam_name.encode("ascii", "ignore").decode() or "built-in",
                    (10, H - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (160,160,160), 1)

        with lock:
            latest_frame = frame.copy()

def gen_frames():
    while True:
        with lock:
            frame = latest_frame
        if frame is None:
            time.sleep(0.03)
            continue
        _, buf = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + buf.tobytes() + b'\r\n')
        time.sleep(0.033)

@app.route('/video')
def video():
    return Response(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/snap')
def snap():
    with lock:
        frame = latest_frame
    if frame is None:
        return "no frame", 503
    ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(SAVE_DIR, f"snap_{ts}.jpg")
    cv2.imwrite(path, frame)
    print(f"저장: {path}")
    return f"saved: {path}"

@app.route('/status')
def status():
    fv = face_vec
    return jsonify(camera=cam_name, pico=pico.status, mode=mode, gesture=gesture_evt and gesture_evt[0],
                   pan=round(pan_cmd, 1), tilt=round(tilt_cmd, 1),
                   face_dx=fv[0] if fv else None, face_dy=fv[1] if fv else None,
                   face_age=round(time.time() - fv[2], 2) if fv else None)

@app.route('/')
def index():
    return '''
    <html><body style="margin:0;background:#111;display:flex;flex-direction:column;align-items:center">
    <h2 style="color:#eee;font-family:sans-serif">Gimbal Cam Test</h2>
    <img src="/video" style="border:2px solid #333;border-radius:8px">
    <a href="/snap" style="margin-top:12px;padding:8px 24px;background:#2a2;color:#fff;
       border-radius:6px;text-decoration:none;font-family:sans-serif">📸 Snapshot</a>
    </body></html>
    '''

if __name__ == '__main__':
    threading.Thread(target=capture_loop, daemon=True).start()
    threading.Thread(target=track_loop, daemon=True).start()
    print("http://localhost:5001 에서 라이브 뷰 확인")
    app.run(host='0.0.0.0', port=5001, debug=False, threaded=True)
