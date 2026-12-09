# app.py — 실행 파일. 카메라 루프(vision.py)와 제어 루프(control.py)를 띄우고 웹 서버를 엶
# 실행: python app.py
#   라이브 뷰  http://localhost:5001
#   상태 JSON  http://localhost:5001/status
#   스냅샷     http://localhost:5001/snap  (snapshots/ 폴더에 저장)
#   텔레그램 봇 pc/telegram_token.txt 가 있으면 켜짐 (상황 알림 + /status /photo /today)

import os, time, threading
from datetime import datetime
import cv2
from flask import Flask, Response, jsonify
from config import PORT, SAVE_DIR
from state import State
from devices import PicoLink
from vision import vision_loop
from control import control_loop
from situation import Situation
from telegram_bot import TelegramBot

st   = State()
pico = PicoLink()
sit  = Situation()
bot  = TelegramBot(st, sit)
sit.notify = bot.notify
app  = Flask(__name__)

def latest_frame():
    with st.lock:
        return st.frame

def mjpeg():
    while True:
        frame = latest_frame()
        if frame is not None:
            _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n"
        time.sleep(0.033)

@app.route("/")
def index():
    return """<html><body style="margin:0;background:#111;display:flex;flex-direction:column;align-items:center">
    <h2 style="color:#eee;font-family:sans-serif">Desk Companion</h2>
    <img src="/video" style="border:2px solid #333;border-radius:8px">
    <a href="/snap" style="margin-top:12px;padding:8px 24px;background:#2a2;color:#fff;border-radius:6px;
       text-decoration:none;font-family:sans-serif">📸 Snapshot</a></body></html>"""

@app.route("/video")
def video():
    return Response(mjpeg(), mimetype="multipart/x-mixed-replace; boundary=frame")

@app.route("/snap")
def snap():
    frame = latest_frame()
    if frame is None:
        return "no frame", 503
    os.makedirs(SAVE_DIR, exist_ok=True)
    path = os.path.join(SAVE_DIR, datetime.now().strftime("snap_%Y%m%d_%H%M%S.jpg"))
    cv2.imwrite(path, frame)
    return f"saved: {path}"

@app.route("/status")
def status():
    face, now = st.face, time.time()
    return jsonify(camera=st.cam_name, pico=pico.status, pico_connected=pico.ser is not None,
                   mode=st.mode, gesture=st.gesture and st.gesture[0],
                   pan=round(st.pan, 1), tilt=round(st.tilt, 1),
                   face_dx=face and face[0], face_dy=face and face[1],
                   face_age=face and round(now - face[2], 2),
                   situation=sit.summary(), telegram=bot.status)

if __name__ == "__main__":
    bot.start()
    threading.Thread(target=vision_loop,  args=(st, pico, sit), daemon=True).start()
    threading.Thread(target=control_loop, args=(st, pico), daemon=True).start()
    print(f"라이브 뷰: http://localhost:{PORT}   상태: http://localhost:{PORT}/status")
    app.run(host="0.0.0.0", port=PORT, debug=False, threaded=True)
