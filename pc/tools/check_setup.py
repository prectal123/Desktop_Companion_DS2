# check_setup.py — 환경·연결 점검. 한 줄씩 [OK]/[WARN]/[FAIL]을 출력하고, FAIL이 하나라도 있으면 종료 코드 1
# 실행 (저장소 루트에서): .venv/bin/python pc/tools/check_setup.py [--no-camera] [--move]
#   --no-camera  카메라 점검 생략 (카메라 권한이 없는 셸·CI에서)
#   --move       Pico에 정면(90°) → 좌우·위아래 ±10° → 정면 명령을 보내 서보가 움직이는지 눈으로 확인
#
# 주의: app.py가 실행 중이면 카메라와 Pico 포트를 이미 쓰고 있어 점검이 실패함 → 먼저 app.py를 끌 것

import os, re, sys, time, socket, subprocess, importlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PC   = os.path.join(ROOT, "pc")
sys.path.insert(0, PC)

failed = False
def report(level, msg):
    global failed
    failed |= level == "FAIL"
    print(f"[{level}] {msg}", flush=True)

def firmware_mismatch():
    # pico/main.py와 pc/config.py에서 반드시 같아야 하는 값 비교. 다른 항목 목록을 돌려줌
    import config
    src = open(os.path.join(ROOT, "pico", "main.py"), encoding="utf-8").read()
    def fw(name):
        m = re.search(rf"^\s*{name}\s*=\s*([-\d.]+)", src, re.M)
        return float(m.group(1)) if m else None
    def fw_pair(a, b):
        m = re.search(rf"^\s*{a}\s*,\s*{b}\s*=\s*([-\d.]+)\s*,\s*([-\d.]+)", src, re.M)
        return (float(m.group(1)), float(m.group(2))) if m else (None, None)
    pairs = [("STIFF", fw("STIFF"), "SPRING_STIFF", config.SPRING_STIFF),
             ("V_MAX", fw("V_MAX"), "SPRING_VMAX", config.SPRING_VMAX),
             ("A_MAX", fw("A_MAX"), "SPRING_AMAX", config.SPRING_AMAX),
             ("UDP_PORT", fw("UDP_PORT"), "PICO_UDP_PORT", config.PICO_UDP_PORT),
             ("PAN_MIN, PAN_MAX", fw_pair("PAN_MIN", "PAN_MAX"), "PAN_MIN, PAN_MAX", (config.PAN_MIN, config.PAN_MAX)),
             ("TILT_MIN, TILT_MAX", fw_pair("TILT_MIN", "TILT_MAX"), "TILT_MIN, TILT_MAX", (config.TILT_MIN, config.TILT_MAX))]
    return [f"pico/main.py {a}={fv} ≠ pc/config.py {b}={cv}" for a, fv, b, cv in pairs
            if (tuple(map(float, cv)) if isinstance(cv, tuple) else float(cv)) != fv]

def check_python():
    v = sys.version_info
    if (3, 9) <= v[:2] <= (3, 12):
        report("OK", f"Python {v.major}.{v.minor}")
    else:
        report("FAIL", f"Python {v.major}.{v.minor} — mediapipe 0.10.x는 3.9~3.12만 지원. 3.11 권장")

def check_packages():
    for mod in ("cv2", "mediapipe", "numpy", "flask", "serial"):
        try:
            importlib.import_module(mod)
            report("OK", f"패키지 {mod}")
        except Exception as e:
            report("FAIL", f"패키지 {mod} 가져오기 실패: {e} — pip install -r pc/requirements.txt")
    for mod, why in (("sounddevice", "마이크 듣기(맞장구·/talk 녹음)"), ("faster_whisper", "/talk 받아쓰기")):
        try:
            importlib.import_module(mod)
            report("OK", f"패키지 {mod}")
        except Exception as e:
            report("WARN", f"패키지 {mod} 없음 ({e}) — {why}가 꺼짐. pip install -r pc/requirements.txt")
    try:
        subprocess.run([sys.executable, "-m", "mpremote", "version"], capture_output=True, timeout=10, check=True)
        report("OK", "mpremote (Pico 펌웨어 업로드용)")
    except Exception:
        report("WARN", "mpremote 없음 — Pico 펌웨어를 올릴 때 필요")

def check_model_and_config():
    import cv2, config
    try:
        cv2.FaceDetectorYN.create(config.MODEL_PATH, "", (config.W, config.H))
        report("OK", "얼굴 인식 모델 pc/yunet.onnx")
    except Exception as e:
        report("FAIL", f"얼굴 인식 모델 로드 실패: {e}")
    bad = firmware_mismatch()
    if bad:
        for b in bad:
            report("FAIL", f"설정 불일치: {b} — 두 파일을 같게 맞추고 펌웨어를 다시 올릴 것")
    else:
        report("OK", "pico/main.py ↔ pc/config.py 스프링·각도 제한 값 일치")
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", config.PORT)) == 0:
            report("WARN", f"포트 {config.PORT}이 이미 사용 중 — app.py가 켜져 있거나 다른 프로그램이 씀 (PORT=5002 로 바꿔 실행 가능)")
        else:
            report("OK", f"웹 포트 {config.PORT} 비어 있음")

def check_camera():
    import config
    from camera_worker import list_cameras
    names = list_cameras()
    if sys.platform == "darwin":
        report("OK" if names else "WARN", f"카메라 목록: {names or '없음'}")
        if config.CAM_INDEX is None and not any(config.PREFER_CAM.lower() in n.lower() for n in names):
            report("FAIL", f"이름에 '{config.PREFER_CAM}'이 들어간 카메라가 없음 — 웹캠 연결 확인. "
                           f"다른 카메라로 시험하려면 PREFER_CAM=<이름 일부> 또는 CAM_INDEX=<번호>")
            return
    W, H = config.W, config.H
    proc = subprocess.Popen([sys.executable, os.path.join(PC, "camera_worker.py")],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        name = proc.stdout.readline().decode(errors="ignore").strip()
        if not name:
            err = proc.stderr.read().decode(errors="ignore")
            hint = " — macOS 카메라 권한 없음: 시스템 설정 → 개인정보 보호 및 보안 → 카메라에서 터미널 앱 허용" \
                   if "not authorized" in err else ""
            report("FAIL", f"카메라 열기 실패{hint}")
            return
        n, t0 = 0, time.time()
        while time.time() - t0 < 3.0:
            buf = proc.stdout.read(W * H * 3)
            if not buf or len(buf) < W * H * 3:
                break
            n += 1
        if n >= 10:
            report("OK", f"카메라 '{name}' 3초간 {n}프레임 (약 {n / 3:.0f}fps)")
        else:
            report("FAIL", f"카메라 '{name}'에서 프레임이 거의 안 옴 ({n}개) — USB 케이블·허브 확인")
    finally:
        proc.kill()
        proc.wait()

def check_pico(move):
    import serial
    from devices import find_pico_port
    port = find_pico_port()
    if not port:
        report("FAIL", "Pico 포트 없음 (VID 0x2E8A) — USB 연결 확인. MicroPython이 설치되어 있어야 포트가 생김")
        return
    try:
        ser = serial.Serial(port, 115200, timeout=0.2, write_timeout=0.5)
    except Exception as e:
        report("FAIL", f"Pico 포트 {port} 열기 실패: {e} — app.py, Thonny 등 포트를 쓰는 프로그램을 끌 것")
        return
    report("OK", f"Pico 포트 {port}")
    if move:
        print("       서보 시험: 정면 → 좌 → 우 → 정면 → 위아래 → 정면 (약 7초)", flush=True)
        for p, t in [(90, 90), (80, 90), (100, 90), (90, 90), (90, 80), (90, 100), (90, 90)]:
            ser.write(f"P{p},T{t}\n".encode())
            ser.flush()
            time.sleep(1.0)
        report("OK", "서보 명령 전송 완료 — 움직이지 않았다면: 서보 전원(5V/GND), 신호선(GP14/GP15), "
                     "Pico에 pico/main.py가 올라가 있는지 확인 (pc/tools/upload_pico.py)")
    ser.close()

if __name__ == "__main__":
    check_python()
    check_packages()
    check_model_and_config()
    if "--no-camera" not in sys.argv:
        check_camera()
    check_pico("--move" in sys.argv)
    print("점검 결과:", "실패 항목 있음" if failed else "모두 통과", flush=True)
    sys.exit(1 if failed else 0)
