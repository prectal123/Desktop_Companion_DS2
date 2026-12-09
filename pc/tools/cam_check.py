# 웹캠에서 영상 프레임이 실제로 들어오는지 4초 동안 확인하고, 마지막 프레임을 pc/snapshots/camcheck.jpg로 저장
#   .venv/bin/python pc/tools/cam_check.py
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import cv2
from camera_worker import BACKEND, pick_camera

idx, name = pick_camera()
if idx is None:
    sys.exit("웹캠을 찾지 못함")
print(f"카메라: {name} (index {idx})", flush=True)
cap = cv2.VideoCapture(idx, BACKEND)
print("열림" if cap.isOpened() else "열기 실패", flush=True)
out = os.path.join(os.path.dirname(__file__), "..", "snapshots", "camcheck.jpg")
t0, reads, good = time.time(), 0, 0
while time.time() - t0 < 4:
    ok, f = cap.read()
    reads += 1
    if ok:
        good += 1
        cv2.imwrite(out, f)
cap.release()
print(f"읽기 {reads}회, 성공 {good}회, {good / 4:.1f} fps → {'정상' if good / 4 > 10 else '영상 안 들어옴'}")
