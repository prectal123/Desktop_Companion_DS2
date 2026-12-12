# vision.py — 카메라 루프: 프레임 받기 → 얼굴(YuNet)·손(MediaPipe) 인식 → 제스처 판별 → HUD 그리기
# 결과는 State(st.face, st.gesture, st.hand_t, st.frame)에 기록. 카메라가 끊기면 프로세스째 다시 띄움
# 얼굴 랜드마크(FaceMesh)로 표정 지표를 뽑아 Situation(자리·앉은 시간·표정)에 넘김. 손 인식과 프레임을 번갈아 씀
# 정면으로 카메라를 보는지(st.eye_contact, 수줍음용), /talk 중이면 화면을 lifelog/talks/에 mp4로 저장

import os, time, collections
import cv2
import mediapipe as mp
from config import *
from devices import CamReader
from behaviors import hand_shape, GestureDetector
from situation import face_features, fmt_dur

CX, CY = W // 2, H // 2
MODE_COLOR = {"TRACK": (0, 220, 0), "ANIM": (255, 120, 255), "SEARCH": (0, 200, 255),
              "PRIVACY": (180, 180, 180), "AWAY": (140, 140, 200)}
EXPR_COLOR = {"SMILE": (0, 220, 255), "DROWSY": (255, 120, 120), "YAWN": (255, 120, 120)}

def vision_loop(st, pico, sit):
    face_det = cv2.FaceDetectorYN.create(MODEL_PATH, "", (W, H), score_threshold=0.6, nms_threshold=0.3, top_k=5)
    mp_hands = mp.solutions.hands
    hands    = mp_hands.Hands(max_num_hands=2, min_detection_confidence=0.6, min_tracking_confidence=0.5)
    mesh     = mp.solutions.face_mesh.FaceMesh(max_num_faces=1, refine_landmarks=True,
                                               min_detection_confidence=0.5, min_tracking_confidence=0.5)
    draw     = mp.solutions.drawing_utils
    gestures = GestureDetector()
    reader, last_t, n = None, 0.0, 0
    face_seen = 0.0
    face_cx   = None      # 이번 프레임 가장 큰 얼굴의 중심 x (제스처 기준)
    frame_ts  = collections.deque(maxlen=60)   # 최근 프레임 시각 (녹화 fps 추정)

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
        frame_ts.append(last_t)
        raw   = reader.frame
        frame = raw.copy()
        rgb   = cv2.cvtColor(raw, cv2.COLOR_BGR2RGB)

        # ── 표정 지표 (MESH_EVERY 프레임마다, 손 인식과 다른 프레임에서) ──
        feats = None
        if n % MESH_EVERY == 1 % MESH_EVERY:
            res = mesh.process(rgb)
            if res.multi_face_landmarks:
                feats = face_features(res.multi_face_landmarks[0], W, H)
            # 정면으로 나를 보는지: 고개가 거의 안 돌아가 있고, 얼굴이 화면 가운데 근처
            st.eye_contact = bool(feats) and abs(feats["yaw"]) < SHY_YAW and st.mode == "TRACK" and \
                st.face is not None and abs(st.face[0]) < W * 0.25 and time.time() - st.face[2] < 0.5

        # ── 얼굴: 가장 큰 얼굴의 화면 가운데 기준 오차 ──
        _, dets = face_det.detect(frame)
        faces = [tuple(int(v) for v in f[:4]) for f in dets] if dets is not None else []
        faces = [f for f in faces if f[2] >= FACE_MIN_PX]   # 멀리 있는 사람·물건을 얼굴로 잘못 잡은 작은 상자는 무시
        face_cx = None
        if faces:
            face_seen = time.time()
            x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
            face_cx = x + w // 2
            st.face = (x + w // 2 - CX, y + h // 2 - CY, last_t)   # 시각은 프레임 도착 시각 (지연 보정용)
            st.face_w = w
        for x, y, w, h in faces:
            fx, fy = x + w // 2, y + h // 2
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 220, 0), 2)
            cv2.arrowedLine(frame, (CX, CY), (fx, fy), (0, 180, 255), 2, tipLength=0.2)
            cv2.putText(frame, f"dx={fx - CX:+d} dy={fy - CY:+d}", (x, y - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 220, 0), 1)

        # ── 손 + 제스처 (HAND_EVERY 프레임마다) ──
        if n % HAND_EVERY == 0:
            result, shapes = hands.process(rgb), []
            for lm in result.multi_hand_landmarks or []:
                st.hand_t = time.time()
                draw.draw_landmarks(frame, lm, mp_hands.HAND_CONNECTIONS)
                shape, (hx, hy), index = hand_shape(lm, W, H)
                shapes.append((shape, (hx, hy), index))
                cv2.putText(frame, shape or "HAND", (hx, hy - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 180, 0), 1)
            if st.mode != "TRACK":
                gestures.reset()
            g = gestures.update(shapes, time.time(), face_cx) if st.mode == "TRACK" else None
            if g:
                st.gesture = (g, time.time())
                print(f"제스처: {g}")
                if g == "V":
                    sit.candid(raw)          # 셔터 끄덕과 함께 사진 한 장
                elif g == "WAVE":
                    sit.log_event("WAVE")

        # ── 상황 (자리·앉은 시간·표정 → 알림) ──
        now = time.time()
        # 고개를 일부러 돌린 동안(프라이버시·동작)은 얼굴이 안 보여도 자리를 떠난 것으로 치지 않음
        sit.update(now, bool(faces), feats, raw, hold=st.mode in ("PRIVACY", "ANIM"),
                   privacy=st.mode == "PRIVACY", face_w=st.face_w if faces else 0)

        # ── /talk 듣기 모드: 화면 녹화 (소리는 audio.py가 같은 이름의 wav로) ──
        talk = st.talk
        if talk:
            with st.lock:
                if talk["video"] is None and st.talk is talk:
                    fps = (len(frame_ts) - 1) / max(frame_ts[-1] - frame_ts[0], 1e-3) if len(frame_ts) > 10 else 15.0
                    path = os.path.join(LIFELOG_DIR, "talks", talk["stem"] + ".mp4")
                    talk["video"] = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), round(min(fps, 30), 1), (W, H))
                if talk["video"] is not None:
                    talk["video"].write(raw)

        # ── HUD ──
        cv2.drawMarker(frame, (CX, CY), (180, 180, 180), cv2.MARKER_CROSS, 40, 1)
        yes = lambda t: "YES" if now - t < HUD_HOLD_SEC else "NO "
        cv2.putText(frame, f"Face: {yes(face_seen)}  Hand: {yes(st.hand_t)}", (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1)
        cv2.putText(frame, f"Mode: {st.mode}", (W - 150, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, MODE_COLOR[st.mode], 2)
        cv2.putText(frame, f"Pan: {st.pan:.0f}  Tilt: {st.tilt:.0f}  Pico: {'OK' if pico.ser else '--'}",
                    (10, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 220), 1)
        s = sit.summary()
        sit_txt = f"Sit {fmt_dur(s['sitting_sec'])}" if s["present"] else "Away"
        sit_txt = sit_txt.replace("시간", "h").replace("분", "m").replace("초", "s")
        cv2.putText(frame, f"{sit_txt}  Expr: {s['expression']}", (10, 66), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    EXPR_COLOR.get(s["expression"], (200, 200, 200)), 2 if s["expression"] in EXPR_COLOR else 1)
        f, b = sit.feats, sit.base
        if f and b:   # 표정 지표: 지금 값 / 평소 값 (임계값 조정용)
            cv2.putText(frame, "eye %.2f/%.2f open %.2f width %.2f/%.2f lift %+.3f/%+.3f yaw %+.2f" % (
                f["eye"], b["eye"], f["open"], f["width"], b["width"], f["lift"], b["lift"], f["yaw"]),
                (10, 86), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (150, 150, 150), 1)
        cv2.putText(frame, st.cam_name.encode("ascii", "ignore").decode(), (10, H - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (160, 160, 160), 1)
        vol = min(1.0, st.voice_rms / max(VOICE_MIN_RMS * 5, 1e-6))   # 소리 크기 막대 (말하면 초록)
        cv2.rectangle(frame, (W - 110, H - 22), (W - 110 + int(100 * vol), H - 14),
                      (0, 220, 0) if st.speaking else (150, 150, 150), -1)
        if st.talk:
            cv2.putText(frame, "REC", (W - 60, 46), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (60, 60, 255), 2)
        with st.lock:
            st.frame, st.raw = frame, raw
