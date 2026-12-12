# app.py — 실행 파일. 카메라 루프(vision.py)와 제어 루프(control.py)를 띄우고 웹 서버를 엶
# 실행: python app.py
#   대시보드   http://localhost:5001  (라이브 화면 + 하루 기록·달력·사진, pc/web/index.html)
#   상태 JSON  http://localhost:5001/status
#   스냅샷     http://localhost:5001/snap  (snapshots/ 폴더에 저장)
#   텔레그램 봇 pc/telegram_token.txt 가 있으면 켜짐 (상황 알림 + /today /talk /peek … 명령)
#   마이크     audio.py — 말소리 크기로 맞장구, /talk 중 녹음

import os, time, threading
from datetime import datetime, date
import cv2
from flask import Flask, Response, jsonify, send_file, abort
from config import PORT, SAVE_DIR
from state import State
from devices import PicoLink
from vision import vision_loop
from control import control_loop
from situation import Situation
from telegram_bot import TelegramBot
from audio import Listener
import diary

st   = State()
pico = PicoLink()
sit  = Situation()
ears = Listener(st, sit.log_event)
bot  = TelegramBot(st, sit, ears)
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

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")

@app.route("/")
def index():
    return send_file(os.path.join(WEB_DIR, "index.html"))

@app.route("/api/now")
def api_now():
    s = sit.summary()
    return jsonify(present=s["present"], sitting_sec=s["sitting_sec"], away_sec=s["away_sec"],
                   expression=s["expression"], mode=st.mode, camera=st.cam_name,
                   pico=pico.ser is not None, telegram=bot.status, mic=st.mic_name,
                   speaking=st.speaking, talk=bool(st.talk),
                   privacy_left=max(0, int(st.privacy_until - time.time())))

@app.route("/api/then/<d>")
def api_then(d):
    try:
        day = date.fromisoformat(d)
    except ValueError:
        abort(400)
    return jsonify(diary.then_and_now(day))

@app.route("/api/day/<d>")
def api_day(d):
    try:
        day = date.fromisoformat(d)
    except ValueError:
        abort(400)
    return jsonify(diary.day(day, sit.summary()))

@app.route("/api/month/<int:y>/<int:m>")
def api_month(y, m):
    if not 1 <= m <= 12:
        abort(400)
    return jsonify(diary.month(y, m))

@app.route("/photo/<kind>/<name>")
def photo(kind, name):
    path = diary.photo_path(kind, name)
    return send_file(path, mimetype="image/jpeg", max_age=86400) if path else abort(404)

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
    with st.lock:
        raw = st.raw if st.raw is not None else frame
    cv2.imwrite(path, raw)
    return jsonify(saved=os.path.basename(path))

@app.route("/status")
def status():
    face, now = st.face, time.time()
    return jsonify(camera=st.cam_name, pico=pico.status, pico_connected=pico.ser is not None,
                   mode=st.mode, gesture=st.gesture and st.gesture[0],
                   pan=round(st.pan, 1), tilt=round(st.tilt, 1),
                   face_dx=face and face[0], face_dy=face and face[1],
                   face_age=face and round(now - face[2], 2),
                   situation=sit.summary(), telegram=bot.status,
                   mic=st.mic_name, voice_rms=round(st.voice_rms, 4), speaking=st.speaking, talk=bool(st.talk),
                   privacy_left=max(0, int(st.privacy_until - time.time())))

if __name__ == "__main__":
    bot.start()
    threading.Thread(target=vision_loop,  args=(st, pico, sit), daemon=True).start()
    threading.Thread(target=control_loop, args=(st, pico, sit.log_event), daemon=True).start()
    ears.start()
    print(f"라이브 뷰: http://localhost:{PORT}   상태: http://localhost:{PORT}/status")
    app.run(host="0.0.0.0", port=PORT, debug=False, threaded=True)
