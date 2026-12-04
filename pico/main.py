# main.py — Pico 펌웨어 (MicroPython). Pico에 /main.py 로 저장
# 명령 형식: "P<pan>,T<tilt>\n"  예) P90,T45 / P90.4,T45.2
# 배선: GP14 = Pan(좌우), GP15 = Tilt(위아래). 서보: SG90 180°. 전원은 외부 5V 권장, GND는 Pico와 공통
#
# 목표가 드문드문 와도 움직임이 매끄럽도록, 20ms마다 임계 감쇠 스프링으로 목표를 따라감
# (목표가 조금씩 바뀌면 일정 속도로 따라가고, 크게 바뀌면 지나치지 않고 도착)

import sys
import select
from machine import Pin, PWM
from time import sleep_ms, ticks_ms, ticks_diff

PAN_PIN, TILT_PIN  = 14, 15
PAN_MIN, PAN_MAX   = 20, 160
TILT_MIN, TILT_MAX = 30, 150
MIN_US, MAX_US     = 500, 2500   # SG90 0°~180° 펄스 폭. 끝에서 서보가 웅웅거리면 600/2400으로 좁힐 것
# ↓ 세 값은 PC cam_test.py의 SPRING_STIFF, SPRING_VMAX, SPRING_AMAX와 반드시 같게 (PC가 이 계산으로 짐벌 위치를 추정)
STIFF   = 15.0                   # 스프링 강도(rad/s). 클수록 반응 빠르고 뚝뚝 끊김. 25는 프레임마다 멈칫, 12는 느림
V_MAX   = 300.0                  # 최대 속도 (°/s). 이전 90
A_MAX   = 3000.0                 # 최대 가속도 (°/s²). 이전 720
TICK_MS = 20                     # 서보 펄스 주기(50Hz)와 같게

class Axis:
    def __init__(self, pin):
        self.pwm = PWM(Pin(pin))
        self.pwm.freq(50)
        self.pos = self.tgt = 90.0
        self.vel = 0.0
        self.write()

    def write(self):
        us = MIN_US + (self.pos / 180) * (MAX_US - MIN_US)
        self.pwm.duty_u16(int(us / 20000 * 65535))

    def step(self, dt):
        acc = STIFF * STIFF * (self.tgt - self.pos) - 2 * STIFF * self.vel
        acc = max(-A_MAX, min(A_MAX, acc))
        self.vel = max(-V_MAX, min(V_MAX, self.vel + acc * dt))
        self.pos += self.vel * dt
        self.write()

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def parse(line):
    try:
        p, t = line.strip().upper().split(",")
        return float(p.lstrip("P")), float(t.lstrip("T"))
    except Exception:
        return None

pan  = Axis(PAN_PIN)
tilt = Axis(TILT_PIN)
sleep_ms(500)

poll = select.poll()
poll.register(sys.stdin, select.POLLIN)
buf  = ""
last = ticks_ms()

while True:
    # 서보 이동을 멈추지 않도록, 들어온 문자만 읽고 바로 넘어감
    while poll.poll(0):
        ch = sys.stdin.read(1)
        if not ch:
            break
        if ch == "\n":
            cmd = parse(buf)
            if cmd:
                pan.tgt  = clamp(cmd[0], PAN_MIN, PAN_MAX)
                tilt.tgt = clamp(cmd[1], TILT_MIN, TILT_MAX)
            buf = ""
        elif ch != "\r":
            buf = buf + ch if len(buf) < 32 else ""

    now = ticks_ms()
    dt = min(ticks_diff(now, last), 100) / 1000
    last = now
    pan.step(dt)
    tilt.step(dt)
    sleep_ms(TICK_MS)
