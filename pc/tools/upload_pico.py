# upload_pico.py — pico/main.py를 Pico에 올리고, 다시 읽어 확인한 뒤 리셋
# 실행 (저장소 루트에서): .venv/bin/python pc/tools/upload_pico.py
# 전제: Pico에 MicroPython이 설치되어 있음 (docs/SETUP.md 참고), app.py·Thonny 등 Pico 포트를 쓰는 프로그램은 꺼져 있음
# 포트를 직접 지정하려면: PICO_PORT=/dev/cu.usbmodemXXXX (Windows: COM5)
# 와이파이 설정 (Pico W / Pico 2 W): .venv/bin/python pc/tools/upload_pico.py --wifi
#   네트워크 이름과 비밀번호를 물어보고 Pico에 /wifi.json 으로 저장 (PC·git에는 남기지 않음). 2.4GHz 네트워크만 됨
#   와이파이 끄기: --wifi-off

import os, sys, json, getpass, tempfile, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "pc"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from devices import find_pico_port
from check_setup import firmware_mismatch

FIRMWARE = os.path.join(ROOT, "pico", "main.py")

def mpremote(port, *args):
    return subprocess.run([sys.executable, "-m", "mpremote", "connect", port, *args],
                          capture_output=True, text=True, timeout=60)

def set_wifi(port):
    ssid = input("와이파이 이름(SSID, 2.4GHz): ").strip()
    if not ssid:
        print("[FAIL] 이름이 비어 있음")
        return False
    pw = getpass.getpass("비밀번호 (화면에 안 보임): ")
    fd, tmp = tempfile.mkstemp(suffix=".json")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump({"ssid": ssid, "password": pw}, f)
        r = mpremote(port, "cp", tmp, ":wifi.json")
    finally:
        os.remove(tmp)                      # 비밀번호를 PC에 남기지 않음
    if r.returncode != 0:
        print(f"[FAIL] wifi.json 저장 실패:\n{r.stdout}{r.stderr}")
        return False
    print(f"[OK] Pico에 와이파이 '{ssid}' 저장")
    return True

def main():
    bad = firmware_mismatch()
    if bad:
        print("[FAIL] 올리기 전에 설정을 맞출 것:\n  " + "\n  ".join(bad))
        return 1
    port = find_pico_port()
    if not port:
        print("[FAIL] Pico 포트 없음 (VID 0x2E8A). USB 연결과 MicroPython 설치를 확인")
        return 1
    print(f"Pico 포트: {port}")
    if "--wifi" in sys.argv and not set_wifi(port):
        return 1
    if "--wifi-off" in sys.argv:
        mpremote(port, "rm", ":wifi.json")
        print("[OK] 와이파이 설정 삭제 (USB만 사용)")

    r = mpremote(port, "cp", FIRMWARE, ":main.py")
    if r.returncode != 0:
        print(f"[FAIL] 업로드 실패:\n{r.stdout}{r.stderr}")
        print("  - 'could not enter raw repl' → Pico USB를 뽑았다 다시 꽂고 재시도")
        print("  - 'failed to access' / 'Resource busy' → app.py, Thonny 등 포트를 쓰는 프로그램을 끌 것")
        return 1

    r = mpremote(port, "cat", ":main.py")
    local = open(FIRMWARE, encoding="utf-8").read().replace("\r\n", "\n").strip()
    if r.returncode != 0 or r.stdout.replace("\r\n", "\n").strip() != local:
        print("[FAIL] 올린 파일을 다시 읽어 비교했더니 다름 — 다시 시도")
        return 1

    mpremote(port, "reset")
    print("[OK] 업로드·확인·리셋 완료. 서보가 정면(90°)으로 이동하면 정상")
    if "--wifi" in sys.argv:
        check_wifi()
    return 0

def check_wifi():
    # 리셋 후 Pico가 와이파이에 붙어 "GIMBAL?"에 답하는지 최대 20초 확인
    import time
    from devices import find_pico_wifi
    print("와이파이 접속 확인 중… (PC도 같은 네트워크에 있어야 함)")
    for _ in range(20):
        addr = find_pico_wifi(timeout=1.0)
        if addr:
            print(f"[OK] 와이파이로 Pico 응답: {addr[0]} — 이제 USB를 뽑고 외부 전원으로 켜도 됨")
            return
        time.sleep(0.2)
    print("[WARN] 와이파이로 Pico를 못 찾음. 이름·비밀번호, 2.4GHz 여부, PC가 같은 네트워크인지 확인")

if __name__ == "__main__":
    sys.exit(main())
