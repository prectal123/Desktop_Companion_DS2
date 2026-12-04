# camera_worker.py — 카메라 하나를 열어 W×H BGR 프레임을 stdout으로 계속 내보내는 자식 프로세스
# devices.CamReader가 띄움. 출력: 첫 줄에 카메라 이름, 그다음부터 W*H*3 바이트 프레임 연속
#
# 별도 프로세스인 이유: macOS는 이벤트 루프 없는 프로세스에서 카메라 목록을 갱신하지 않아,
# 웹캠이 USB에서 빠졌다 붙으면 같은 프로세스로는 다시 열 수 없음 → 부모가 이 프로세스를 죽이고 새로 띄워 재연결
#
# 카메라 고르기
#   CAM_INDEX 지정  → 그 번호를 그대로 엶 (모든 OS)
#   macOS           → 이름에 PREFER_CAM이 들어간 카메라만 엶. 없으면 실패(부모가 재시도) — 짐벌에 안 달린 내장 카메라로 넘어가지 않게
#   그 밖의 OS      → 0번 카메라

import cv2, sys, os, time, json, subprocess, threading
from config import PREFER_CAM, CAM_INDEX, W, H

FIRST_FRAME_SEC = 3.0   # 연 뒤 이 시간 안에 첫 프레임이 없으면 종료 (USB가 흔들리는 중에 열면 영영 안 오기도 함)
BACKEND = {"darwin": cv2.CAP_AVFOUNDATION, "win32": cv2.CAP_DSHOW}.get(sys.platform, cv2.CAP_ANY)

def list_cameras():
    # macOS 카메라 이름 목록 (OpenCV 번호 순서). 다른 OS는 빈 목록
    if sys.platform != "darwin":
        return []
    try:
        out = subprocess.run(["system_profiler", "SPCameraDataType", "-json"],
                             capture_output=True, text=True, timeout=5).stdout
        cams = json.loads(out).get("SPCameraDataType", [])
    except Exception:
        return []
    cams.sort(key=lambda c: c.get("spcamera_unique-id", ""))   # OpenCV(AVFoundation)는 고유 ID 문자열 순으로 번호를 매김
    return [c.get("_name", "?") for c in cams]

def pick_camera():
    if CAM_INDEX is not None:
        return int(CAM_INDEX), f"camera {CAM_INDEX}"
    if sys.platform != "darwin":
        return 0, "camera 0"
    for i, n in enumerate(list_cameras()):
        if PREFER_CAM.lower() in n.lower():
            return i, n
    return None, None

def exit_when_orphaned():
    parent = os.getppid()
    while os.getppid() == parent:
        time.sleep(0.5)
    os._exit(0)

def main():
    threading.Thread(target=exit_when_orphaned, daemon=True).start()
    idx, name = pick_camera()
    if idx is None:
        sys.exit(1)
    cap = cv2.VideoCapture(idx, BACKEND)
    if not cap.isOpened():
        sys.exit(1)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, H)

    out = sys.stdout.buffer
    out.write((name + "\n").encode())
    out.flush()
    got_frame = threading.Event()
    threading.Thread(target=lambda: got_frame.wait(FIRST_FRAME_SEC) or os._exit(1), daemon=True).start()
    while True:
        ok, f = cap.read()
        if not ok:
            time.sleep(0.03)
            continue
        got_frame.set()
        if f.shape[0] != H or f.shape[1] != W:
            f = cv2.resize(f, (W, H))
        try:
            out.write(f.tobytes())
            out.flush()
        except BrokenPipeError:
            os._exit(0)

if __name__ == "__main__":
    main()
