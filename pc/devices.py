# devices.py — 하드웨어 연결: 카메라(CamReader)와 Pico(PicoLink). 둘 다 끊기면 알아서 다시 연결

import os, sys, time, threading, subprocess
import numpy as np
import serial, serial.tools.list_ports
from config import W, H, OPEN_GRACE, LOST_SEC, PICO_PORT, BAUD

PICO_VID = 0x2E8A   # Raspberry Pi 제조사 ID. 웹캠도 시리얼 포트를 만들 수 있어 이름이 아니라 이 ID로 찾음
WORKER   = os.path.join(os.path.dirname(os.path.abspath(__file__)), "camera_worker.py")

def find_pico_port():
    return PICO_PORT or next((p.device for p in serial.tools.list_ports.comports() if p.vid == PICO_VID), None)

class CamReader:
    # camera_worker.py 자식 프로세스를 띄워 프레임을 받음. stale()이면 close() 후 새로 만들 것
    def __init__(self):
        self.proc = subprocess.Popen([sys.executable, WORKER], stdout=subprocess.PIPE)
        self.name = ""                    # 열린 카메라 이름. 비어 있으면 아직 못 엶
        self.frame, self.t = None, 0.0     # 최신 프레임과 도착 시각
        self.opened_at = time.time()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        line = self.proc.stdout.readline()
        if not line:
            return
        self.name = line.decode(errors="ignore").strip()
        print(f"카메라 연결: {self.name}")
        size = W * H * 3
        while True:
            buf = self.proc.stdout.read(size)
            if buf is None or len(buf) < size:
                return
            self.frame, self.t = np.frombuffer(buf, np.uint8).reshape(H, W, 3), time.time()

    def stale(self):
        if self.proc.poll() is not None:
            return True
        if self.t == 0.0:
            return time.time() - self.opened_at > OPEN_GRACE
        return time.time() - self.t > LOST_SEC

    def close(self):
        self.proc.kill()
        self.proc.wait()

class PicoLink:
    # "P<pan>,T<tilt>\n" 명령 전송. 포트가 없거나 끊기면 2초마다 다시 연결 시도
    def __init__(self):
        self.ser, self.status, self.next_try = None, "not connected", 0.0

    def _connect(self):
        port = find_pico_port()
        if not port:
            self.status = "not found"
            return
        try:
            self.ser = serial.Serial(port, BAUD, timeout=0.1, write_timeout=0.2)
            self.status = f"connected: {port}"
            print(f"Pico 연결: {port}")
        except Exception as e:
            self.ser, self.status = None, f"open failed: {e}"

    def send(self, pan, tilt):
        if self.ser is None:
            if time.time() < self.next_try:
                return False
            self.next_try = time.time() + 2.0
            self._connect()
            if self.ser is None:
                return False
        try:
            self.ser.write(f"P{pan:.1f},T{tilt:.1f}\n".encode())
            return True
        except Exception as e:
            print(f"Pico 전송 실패: {e} — 재연결 예정")
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser, self.status = None, "disconnected"
            return False
