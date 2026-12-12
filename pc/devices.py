# devices.py — 하드웨어 연결: 카메라(CamReader)와 Pico(PicoLink: USB 또는 와이파이). 둘 다 끊기면 알아서 다시 연결

import os, sys, time, socket, threading, subprocess
import numpy as np
import serial, serial.tools.list_ports
from config import W, H, OPEN_GRACE, LOST_SEC, PICO_PORT, BAUD, PICO_LINK, PICO_HOST, PICO_UDP_PORT, WIFI_ALIVE_SEC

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

class UdpTransport:
    # 와이파이(UDP)로 Pico에 명령을 보냄. 1초마다 "GIMBAL?"을 보내 응답을 확인하고, 끊기면 link.drop() 호출
    def __init__(self, link, addr):
        self.link, self.addr = link, addr
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(1.0)
        self.last_reply, self.closed = time.time(), False
        threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self):
        while not self.closed:
            try:
                self.sock.sendto(b"GIMBAL?", self.addr)
                data, _ = self.sock.recvfrom(64)
                if data.startswith(b"GIMBAL"):
                    self.last_reply = time.time()
            except OSError:
                pass
            if time.time() - self.last_reply > WIFI_ALIVE_SEC:
                self.link.drop(self, "wifi lost")
                return
            time.sleep(0.5)

    def write(self, data):
        self.sock.sendto(data, self.addr)

    def close(self):
        self.closed = True
        self.sock.close()

def find_pico_wifi(timeout=0.6):
    # PICO_HOST가 있으면 그 주소에, 없으면 같은 네트워크 전체에 "GIMBAL?"을 보내 답한 Pico의 (IP, 포트)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(timeout)
    try:
        s.sendto(b"GIMBAL?", (PICO_HOST or "255.255.255.255", PICO_UDP_PORT))
        while True:
            data, addr = s.recvfrom(64)
            if data.startswith(b"GIMBAL"):
                return addr
    except OSError:
        return None
    finally:
        s.close()

class PicoLink:
    # "P<pan>,T<tilt>\n" 명령 전송. USB 시리얼 또는 와이파이(UDP). 없거나 끊기면 2초마다 다시 연결 시도
    # self.ser: 연결된 전송 수단 (serial.Serial 또는 UdpTransport). None이면 끊김 — control.py가 이것으로 연결 여부를 봄
    def __init__(self):
        self.ser, self.status, self.next_try = None, "not connected", 0.0
        self.lock = threading.Lock()

    def _connect(self):
        if PICO_LINK in ("usb", "auto"):
            port = find_pico_port()
            if port:
                try:
                    self.ser = serial.Serial(port, BAUD, timeout=0.1, write_timeout=0.2)
                    self.status = f"connected: {port}"
                    print(f"Pico 연결 (USB): {port}")
                    return
                except Exception as e:
                    self.status = f"open failed: {e}"
                    if PICO_LINK == "usb":
                        return
        if PICO_LINK in ("wifi", "auto"):
            addr = find_pico_wifi()
            if addr:
                self.ser = UdpTransport(self, addr)
                self.status = f"connected: wifi {addr[0]}"
                print(f"Pico 연결 (와이파이): {addr[0]}:{addr[1]}")
                return
        self.status = "not found"

    def drop(self, transport, why):
        with self.lock:
            if self.ser is transport:
                print(f"Pico 연결 끊김: {why} — 재연결 예정")
                try:
                    transport.close()
                except Exception:
                    pass
                self.ser, self.status = None, "disconnected"

    def send(self, pan, tilt):
        if self.ser is None:
            if time.time() < self.next_try:
                return False
            self.next_try = time.time() + 2.0
            self._connect()
            if self.ser is None:
                return False
        ser = self.ser
        try:
            ser.write(f"P{pan:.1f},T{tilt:.1f}\n".encode())
            return True
        except Exception as e:
            self.drop(ser, f"전송 실패 ({e})")
            return False
