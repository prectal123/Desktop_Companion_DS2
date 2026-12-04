# vision.py — 카메라 루프: 프레임 받기 → 얼굴(YuNet)·손(MediaPipe) 인식 → 제스처 판별 → HUD 그리기
# 결과는 State(st.face, st.gesture, st.hand_t, st.frame)에 기록. 카메라가 끊기면 프로세스째 다시 띄움

import time
import cv2
import mediapipe as mp
from config import *
from devices import CamReader
from behaviors import hand_shape, GestureDetector

CX, CY = W // 2, H // 2
MODE_COLOR = {"TRACK": (0, 220, 0), "ANIM": (255, 120, 255), "SEARCH": (0, 200, 255)}

def vision_loop(st, pico):
    face_det = cv2.FaceDetectorYN.create(MODEL_PATH, "", (W, H), score_threshold=0.6, nms_threshold=0.3, top_k=5)
    mp_hands = mp.solutions.hands
    hands    = mp_hands.Hands(max_num_hands=2, min_detection_confidence=0.6, min_tracking_confidence=0.5)
    draw     = mp.solutions.drawing_utils
    gestures = GestureDetector()
    reader, last_t, n = None, 0.0, 0
    face_seen = 0.0

    while True:
        # ── 카메라 연결 유지 ──
        if reader is None:
            reader, last_t = CamReader(), 0.0
        if reader.stale():
            if reader.name:   # 카메라를 기다리는 동안의 연속 실패는 출력하지 않음
                print(f"카메라 끊김: {reader.name} — 재연결")
            reader.close()
            reader, st.cam_name = None, ""
            time.sleep(RETRY_DELAY)
            continue
        st.cam_name = reader.name
        if reader.t == last_t:
            time.sleep(0.005)
            continue
        last_t, n = reader.t, n + 1
        frame = reader.frame.copy()

        # ── 얼굴: 가장 큰 얼굴의 화면 가운데 기준 오차 ──
        _, raw = face_det.detect(frame)
        faces = [tuple(int(v) for v in f[:4]) for f in raw] if raw is not None else []
        if faces:
            face_seen = time.time()
            x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
            st.face = (x + w // 2 - CX, y + h // 2 - CY, last_t)   # 시각은 프레임 도착 시각 (지연 보정용)
        for x, y, w, h in faces:
            fx, fy = x + w // 2, y + h // 2
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 220, 0), 2)
            cv2.arrowedLine(frame, (CX, CY), (fx, fy), (0, 180, 255), 2, tipLength=0.2)
            cv2.putText(frame, f"dx={fx - CX:+d} dy={fy - CY:+d}", (x, y - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 220, 0), 1)

        # ── 손 + 제스처 (HAND_EVERY 프레임마다) ──
        if n % HAND_EVERY == 0:
            result, shapes = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), []
            for lm in result.multi_hand_landmarks or []:
                st.hand_t = time.time()
                draw.draw_landmarks(frame, lm, mp_hands.HAND_CONNECTIONS)
                shape, (hx, hy) = hand_shape(lm, W, H)
                shapes.append((shape, (hx, hy)))
                cv2.putText(frame, shape or "HAND", (hx, hy - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 180, 0), 1)
            g = gestures.update(shapes, time.time())
            if g:
                st.gesture = (g, time.time())
                print(f"제스처: {g}")

        # ── HUD ──
        now = time.time()
        cv2.drawMarker(frame, (CX, CY), (180, 180, 180), cv2.MARKER_CROSS, 40, 1)
        yes = lambda t: "YES" if now - t < HUD_HOLD_SEC else "NO "
        cv2.putText(frame, f"Face: {yes(face_seen)}  Hand: {yes(st.hand_t)}", (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1)
        cv2.putText(frame, f"Mode: {st.mode}", (W - 150, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, MODE_COLOR[st.mode], 2)
        cv2.putText(frame, f"Pan: {st.pan:.0f}  Tilt: {st.tilt:.0f}  Pico: {'OK' if pico.ser else '--'}",
                    (10, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 220), 1)
        cv2.putText(frame, st.cam_name.encode("ascii", "ignore").decode(), (10, H - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (160, 160, 160), 1)
        with st.lock:
            st.frame = frame
