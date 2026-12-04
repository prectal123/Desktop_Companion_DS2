# upload_pico.py — pico/main.py를 Pico에 올리고, 다시 읽어 확인한 뒤 리셋
# 실행 (저장소 루트에서): .venv/bin/python pc/tools/upload_pico.py
# 전제: Pico에 MicroPython이 설치되어 있음 (docs/SETUP.md 참고), app.py·Thonny 등 Pico 포트를 쓰는 프로그램은 꺼져 있음
# 포트를 직접 지정하려면: PICO_PORT=/dev/cu.usbmodemXXXX (Windows: COM5)

import os, sys, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "pc"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from devices import find_pico_port
from check_setup import firmware_mismatch

FIRMWARE = os.path.join(ROOT, "pico", "main.py")

def mpremote(port, *args):
    return subprocess.run([sys.executable, "-m", "mpremote", "connect", port, *args],
                          capture_output=True, text=True, timeout=60)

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
    return 0

if __name__ == "__main__":
    sys.exit(main())
