# camera_worker.py — 카메라 하나를 열어 W×H BGR 프레임을 stdout으로 계속 내보냄
# 실행: python camera_worker.py <PREFER_CAM> <W> <H>   (cam_test.py가 자식 프로세스로 띄움)
# 출력: 첫 줄에 카메라 이름, 그다음부터 W*H*3 바이트 프레임 연속
#
# macOS는 이벤트 루프 없는 프로세스에서 카메라 목록을 갱신하지 않아, 웹캠이 USB에서 빠졌다 붙으면
# 같은 프로세스로는 다시 열 수 없음 → 부모가 이 프로세스를 죽이고 새로 띄우는 방식으로 재연결

import cv2, sys, os, time, json, subprocess, threading

FIRST_FRAME_SEC = 3.0   # 카메라를 연 뒤 이 시간 안에 첫 프레임이 없으면 종료

def list_cameras():
    try:
        out = subprocess.run(["system_profiler", "SPCameraDataType", "-json"],
                             capture_output=True, text=True, timeout=5).stdout
        cams = json.loads(out).get("SPCameraDataType", [])
    except Exception:
        return []
    # OpenCV(AVFoundation)는 카메라 번호를 고유 ID 문자열 순으로 매김
    cams.sort(key=lambda c: c.get("spcamera_unique-id", ""))
    return [c.get("_name", "?") for c in cams]

def pick_camera(prefer):
    names = list_cameras()
    for i, n in enumerate(names):
        if prefer.lower() in n.lower():
            return i, n
    # 웹캠이 없으면 다른 카메라로 넘어가지 않고 실패 → 부모가 웹캠이 다시 잡힐 때까지 재시도
    return None, None

def exit_when_orphaned():
    parent = os.getppid()
    while os.getppid() == parent:
        time.sleep(0.5)
    os._exit(0)

def exit_if_no_frame(got_frame):
    # USB가 흔들리는 중에 열면 프레임이 영영 안 오거나 read()가 멈춤 → 빨리 포기해 부모가 즉시 재시도하게 함
    if not got_frame.wait(FIRST_FRAME_SEC):
        os._exit(1)

def main():
    prefer, w, h = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    threading.Thread(target=exit_when_orphaned, daemon=True).start()

    idx, name = pick_camera(prefer)
    if idx is None:
        sys.exit(1)
    cap = cv2.VideoCapture(idx, cv2.CAP_AVFOUNDATION)
    if not cap.isOpened():
        sys.exit(1)
    cap.set(cv2.CAP_PROP_BUFFERSIZE,   1)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  w)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)

    out = sys.stdout.buffer
    out.write((name + "\n").encode())
    out.flush()
    got_frame = threading.Event()
    threading.Thread(target=exit_if_no_frame, args=(got_frame,), daemon=True).start()
    while True:
        ok, f = cap.read()
        if not ok:
            time.sleep(0.03)
            continue
        got_frame.set()
        if f.shape[0] != h or f.shape[1] != w:
            f = cv2.resize(f, (w, h))
        try:
            out.write(f.tobytes())
            out.flush()
        except BrokenPipeError:
            os._exit(0)

if __name__ == "__main__":
    main()
