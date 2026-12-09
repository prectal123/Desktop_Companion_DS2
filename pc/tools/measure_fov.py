# 카메라 화각(HFOV/VFOV)을 짐벌로 직접 측정
# 짐벌을 알려진 각도만큼 돌리고 화면이 몇 px 밀리는지(위상 상관) 재서 화각을 계산.
# app.py를 끈 뒤, 카메라 권한이 있는 터미널에서 실행. 측정 중에는 카메라 앞에서 비켜 주세요(배경이 멈춰 있어야 정확).
#   .venv/bin/python pc/tools/measure_fov.py
import math, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import cv2, numpy as np, serial
from camera_worker import BACKEND, pick_camera
from config import W, H
from devices import find_pico_port

STEP = 8.0      # 가운데에서 ±STEP도씩 돌림

port = find_pico_port()
if not port:
    sys.exit("Pico를 찾지 못함")
idx, name = pick_camera()
if idx is None:
    sys.exit("웹캠을 찾지 못함")
cap = cv2.VideoCapture(idx, BACKEND)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, W)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, H)
s = serial.Serial(port, 115200, timeout=0.5)
time.sleep(0.3)
print(f"카메라: {name}   Pico: {port}", flush=True)

def grab(pan, tilt):
    s.write(f"P{pan:.1f},T{tilt:.1f}\n".encode())
    time.sleep(1.2)                     # 도착 + 흔들림 가라앉기
    for _ in range(6):                  # 버퍼에 남은 옛 프레임 버리기
        cap.read()
    frames = []
    for _ in range(5):
        ok, f = cap.read()
        if ok:
            frames.append(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32))
    if not frames:
        sys.exit("프레임을 못 받음")
    return np.median(np.stack(frames), axis=0).astype(np.float32)

win = cv2.createHanningWindow((W, H), cv2.CV_32F)
def shift(a, b):
    (sx, sy), resp = cv2.phaseCorrelate(a, b, win)
    return sx, sy, resp

def fov(px, deg, size):
    # 핀홀: 화면 중심에서 ±deg 돌리면 2·f·tan(deg) px 이동. f로부터 화각 계산
    f = abs(px) / (2 * math.tan(math.radians(deg)))
    return 2 * math.degrees(math.atan(size / 2 / f))

grab(90, 90)
a = grab(90 - STEP, 90); b = grab(90 + STEP, 90)
sx, sy, rp = shift(a, b)
print(f"Pan {2*STEP:.0f}° 회전 → 화면 이동 x={sx:+.1f}px (y={sy:+.1f}, 신뢰도 {rp:.2f})", flush=True)
a = grab(90, 90 - STEP); b = grab(90, 90 + STEP)
tx, ty, rt = shift(a, b)
print(f"Tilt {2*STEP:.0f}° 회전 → 화면 이동 y={ty:+.1f}px (x={tx:+.1f}, 신뢰도 {rt:.2f})", flush=True)
s.write(b"P90.0,T90.0\n"); time.sleep(0.5); s.close(); cap.release()

hf, vf = fov(sx, STEP, W), fov(ty, STEP, H)
print(f"\n측정 화각: HFOV ≈ {hf:.1f}°, VFOV ≈ {vf:.1f}°")
if min(rp, rt) < 0.1:
    print("[WARN] 신뢰도가 낮음 — 배경이 단조롭거나 움직이는 물체가 있었을 수 있음. 다시 측정 권장")
