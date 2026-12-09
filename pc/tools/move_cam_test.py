# 짐벌을 여러 자세로 움직이는 동안 웹캠을 계속 켜 두고, 자세마다 프레임이 끊기지 않고 들어왔는지 기록
# 케이블이 특정 각도에서 꺾여 끊기는지 찾는 용도. app.py를 끈 뒤 카메라 권한이 있는 터미널에서 실행
#   .venv/bin/python pc/tools/move_cam_test.py
import os, sys, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import cv2, serial
from camera_worker import BACKEND, pick_camera
from devices import find_pico_port

POSES = [(90, 90), (50, 70), (130, 110), (40, 120), (140, 60), (90, 140), (90, 40),
         (60, 90), (120, 90), (30, 90), (150, 90), (70, 130), (110, 50), (90, 90)]
MOVE_SEC, HOLD_SEC = 1.2, 1.0

port = find_pico_port()
if not port:
    sys.exit("Pico를 찾지 못함 — USB를 다시 꽂아 주세요")
idx, name = pick_camera()
if idx is None:
    sys.exit("웹캠을 찾지 못함")
cap = cv2.VideoCapture(idx, BACKEND)
print(f"Pico: {port}   카메라: {name} (index {idx})", flush=True)

frames, last_t, gap_max, fails = 0, time.time(), 0.0, 0
lock, stop = threading.Lock(), False
def reader():
    global frames, last_t, gap_max, fails
    while not stop:
        ok, _ = cap.read()
        now = time.time()
        with lock:
            if ok:
                gap_max = max(gap_max, now - last_t)
                frames, last_t = frames + 1, now
            else:
                fails += 1
                time.sleep(0.05)
threading.Thread(target=reader, daemon=True).start()
time.sleep(1.5)                       # 카메라 워밍업

s = serial.Serial(port, 115200, timeout=0.5)
time.sleep(0.3)
cur = [90.0, 90.0]
bad = []
for p, t in POSES:
    with lock:
        frames, gap_max, fails, last_t = 0, 0.0, 0, time.time()
    a = cur[:]
    n = int(MOVE_SEC / 0.05)
    for i in range(n + 1):
        f = i / n; f = f * f * (3 - 2 * f)
        s.write(f"P{a[0] + (p - a[0]) * f:.1f},T{a[1] + (t - a[1]) * f:.1f}\n".encode())
        time.sleep(0.05)
    cur[:] = [p, t]
    time.sleep(HOLD_SEC)
    with lock:
        fps = frames / (MOVE_SEC + HOLD_SEC)
        gap = max(gap_max, time.time() - last_t)
        f_ = fails
    ok = fps > 10 and gap < 0.5 and f_ == 0
    if not ok:
        bad.append((p, t))
    print(f"pan {p:3d} tilt {t:3d}   {fps:4.1f} fps   최대 공백 {gap:4.2f}s   실패 {f_:3d}   {'OK' if ok else '끊김!'}", flush=True)
s.write(b"P90.0,T90.0\n")
s.close()
stop = True
time.sleep(0.2)
cap.release()
print("끝 — 90/90 복귀.", "끊긴 자세: " + ", ".join(f"({p},{t})" for p, t in bad) if bad else "모든 자세에서 영상 정상")
