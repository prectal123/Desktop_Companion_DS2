# 촬영용: 짐벌의 동작 애니메이션을 정면(90°, 90°)에서 차례로 반복 재생 (카메라·얼굴 인식 없이 Pico만 사용)
# 실행 (저장소 루트에서, app.py는 끈 상태로): .venv/bin/python pc/tools/demo_motions.py [-n 반복] [--gap 초] [동작 ...]
#   예) demo_motions.py -n 5 SHY PEEK      → 수줍음 5번, 엿보기 5번
#   동작 이름: CIRCLE SHUTTER SHY GLANCE PEEK LISTEN_NOD DEEP_NOD YES NO THINK PRIVACY DROOP BREATHE
#   기본 목록은 BREATHE(36초)를 뺀 전부. 각 동작은 정면에서 시작해 정면으로 끝나고, 사이에 --gap초 정면에 멈춤
import argparse, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from config import PAN_MIN, PAN_MAX, TILT_MIN, TILT_MAX, TILT_DIR, DROOP_DEG, LOOKAWAY_TURN
from behaviors import ANIM_SEC, anim_offset, privacy_offset, ease
from devices import PicoLink

HOME = (90.0, 90.0)
HZ = 50
HOLD = 1.5   # PRIVACY·DROOP: 끝까지 간 자세로 머무는 시간(초)
DEFAULT = ["CIRCLE", "SHUTTER", "SHY", "GLANCE", "PEEK", "LISTEN_NOD", "DEEP_NOD",
           "YES", "NO", "THINK", "PRIVACY", "DROOP"]

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def offset(kind, t):
    # 동작 시작 t초 뒤의 (pan, tilt) 오프셋, 끝났으면 None
    if kind in ANIM_SEC:
        return anim_offset(kind, t, HOME) if t < ANIM_SEC[kind] else None
    turn = LOOKAWAY_TURN if kind == "PRIVACY" else 3.0
    total = 2 * turn + HOLD
    if t >= total:
        return None
    e = min(t / turn, 1.0, (total - t) / turn)   # 0 → 1 → 머묾 → 0
    if kind == "PRIVACY":
        return privacy_offset(e, t, HOME)
    return 0.0, TILT_DIR * DROOP_DEG * ease(e)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kinds", nargs="*", default=DEFAULT)
    ap.add_argument("-n", type=int, default=3, help="동작마다 반복 횟수")
    ap.add_argument("--gap", type=float, default=0.7, help="동작 사이 정면에 멈추는 시간(초)")
    a = ap.parse_args()
    bad = [k for k in a.kinds if k not in ANIM_SEC and k not in ("PRIVACY", "DROOP")]
    if bad:
        sys.exit(f"모르는 동작: {bad}")

    pico = PicoLink()
    def send(p, t):
        pico.send(clamp(HOME[0] + p, PAN_MIN, PAN_MAX), clamp(HOME[1] + t, TILT_MIN, TILT_MAX))
    def center(sec):
        end = time.time() + sec
        while time.time() < end:
            send(0, 0)
            time.sleep(1 / HZ)

    end = time.time() + 10   # USB가 없으면 와이파이로 찾음 — 최대 10초 기다림
    while pico.ser is None and time.time() < end:
        send(0, 0)
        time.sleep(0.2)
    center(1.5)
    if pico.ser is None:
        sys.exit(f"Pico 연결 실패: {pico.status}")
    print(f"Pico: {pico.status}", flush=True)
    try:
        for kind in a.kinds:
            for i in range(a.n):
                print(f"{kind} {i + 1}/{a.n}", flush=True)
                t0 = time.time()
                while (off := offset(kind, time.time() - t0)) is not None:
                    send(*off)
                    time.sleep(1 / HZ)
                center(a.gap)
    except KeyboardInterrupt:
        pass
    center(0.5)
    print("끝 — 정면", flush=True)

if __name__ == "__main__":
    main()
