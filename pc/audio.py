# audio.py — 듣기: 마이크 소리 크기로 "말하는 중 / 한마디 끝 / 이야기 끝"을 판단 (항상 켜짐, 가벼움)
#   내용은 알아듣지 않고 저장도 하지 않음. control.py가 이 신호로 맞장구 끄덕임
#   /talk 듣기 모드일 때만 녹음(wav) — 화면은 vision.py가 같은 이름의 mp4로 저장
#   /done 뒤 받아쓰기(faster-whisper)는 별도 스레드에서 한 번에 (TALK_TRANSCRIBE)
#
# 마이크: 이름에 PREFER_MIC("WEBCAM")가 들어간 장치. 없으면 기본 마이크를 쓰다가, 웹캠이 꽂히면 그쪽으로 바꿈
# macOS: 앱을 실행한 터미널 앱에 마이크 권한이 있어야 함 (없으면 소리 크기가 계속 0)

import os, time, wave, threading
from datetime import datetime
import numpy as np
from config import *

RATE, BLOCK = 16000, 480          # 16kHz, 30ms 단위
TALK_DIR = os.path.join(LIFELOG_DIR, "talks")

def _pick(sd):
    devs = [(i, d) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]
    for i, d in devs:
        if PREFER_MIC.lower() in d["name"].lower():
            return i, d["name"], True
    try:
        i = sd.default.device[0]
        if i is not None and i >= 0:
            return i, sd.query_devices(i)["name"], False
    except Exception:
        pass
    return (devs[0][0], devs[0][1]["name"], False) if devs else (None, "", False)

class Listener:
    def __init__(self, st, on_event=None):
        self.st = st
        self.on_event = on_event or (lambda event, detail="": None)
        self.wav = None
        self.lock = threading.Lock()
        self.whisper = None
        self.jobs = []                  # 받아쓰기 대기 중인 파일

    def start(self):
        try:
            import sounddevice  # noqa: F401
        except Exception as e:
            print(f"듣기: sounddevice를 불러오지 못해 꺼짐 ({e}) — pip install -r pc/requirements.txt")
            return
        threading.Thread(target=self._loop, daemon=True).start()

    # ── 마이크 루프: 장치가 끊기거나 더 나은 장치(웹캠)가 생기면 다시 엶 ──
    def _loop(self):
        import sounddevice as sd
        while True:
            try:
                sd._terminate(); sd._initialize()     # 장치 목록 새로 읽기 (꽂고 뺀 것 반영)
                idx, name, preferred = _pick(sd)
                if idx is None:
                    self.st.mic_name = ""
                    time.sleep(5)
                    continue
                self.st.mic_name = name
                print(f"듣기: 마이크 '{name}'" + ("" if preferred else f" (이름에 '{PREFER_MIC}' 들어간 마이크가 없어 기본 마이크)"))
                self._run(sd, idx, preferred)
            except Exception as e:
                print(f"듣기: 마이크 오류 ({e}) — 다시 시도")
            self.st.mic_name, self.st.speaking = "", False
            time.sleep(3)

    def _run(self, sd, idx, preferred):
        floor, speech_t, talk_t, silent_t = 0.002, 0.0, None, None
        phrase_start, voiced = None, 0
        recheck = time.time() + 15
        with sd.InputStream(device=idx, channels=1, samplerate=RATE, blocksize=BLOCK, dtype="float32") as stream:
            while True:
                data, _ = stream.read(BLOCK)
                now = time.time()
                x = data[:, 0]
                rms = float(np.sqrt(np.mean(x * x)))
                self.st.voice_rms = rms
                # 주변 소음 크기: 조용할 때 빠르게 내려가고, 시끄러우면 아주 천천히 올라감 (말소리가 소음으로 굳지 않게)
                floor = floor * 0.95 + rms * 0.05 if rms < floor else floor * 1.0005
                floor = max(floor, 1e-4)
                loud = rms > floor * VOICE_RATIO and rms > VOICE_MIN_RMS
                voiced = min(voiced + 1, 5) if loud else max(voiced - 1, 0)
                if voiced >= 3:                         # 0.1초쯤 이어진 소리부터 말로 봄 (딸깍 소리 무시)
                    speech_t, silent_t = now, None
                    phrase_start = phrase_start or now
                    talk_t = talk_t or now
                    self.st.speaking = True
                else:
                    silent_t = silent_t or now
                    quiet = now - speech_t
                    if phrase_start and quiet >= PHRASE_PAUSE:
                        if speech_t - phrase_start >= PHRASE_MIN:
                            self.st.voice_evt = ("PAUSE", now)
                        phrase_start = None
                    if talk_t and quiet >= LISTEN_END_SEC:
                        if speech_t - talk_t >= LISTEN_MIN_TALK:
                            self.st.voice_evt = ("END", now)
                        talk_t = None
                    if quiet > 0.3:
                        self.st.speaking = False
                with self.lock:
                    if self.wav:
                        self.wav.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
                # 웹캠 마이크가 아닌 걸 쓰는 중이면 가끔 웹캠이 꽂혔는지 확인
                if not preferred and now > recheck:
                    recheck = now + 15
                    if not self.st.talk and PREFER_MIC.lower() in " ".join(
                            d["name"].lower() for d in sd.query_devices() if d["max_input_channels"] > 0):
                        return

    # ── /talk 듣기 모드 ──
    def start_talk(self):
        if self.st.talk:
            return False
        os.makedirs(TALK_DIR, exist_ok=True)
        stem = f"talk_{datetime.now():%Y%m%d_%H%M%S}"
        w = wave.open(os.path.join(TALK_DIR, stem + ".wav"), "wb")
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        with self.lock:
            self.wav = w
        self.st.talk = {"start": time.time(), "stem": stem, "video": None}
        self.on_event("TALK_START", stem)
        return True

    def stop_talk(self):
        # 녹음을 닫고 (초, 파일 이름) 반환. 받아쓰기는 뒤에서
        talk = self.st.talk
        if not talk:
            return None
        self.st.talk = None
        with self.lock:
            w, self.wav = self.wav, None
        if w:
            w.close()
        with self.st.lock:
            v, talk["video"] = talk["video"], None
        if v is not None:
            v.release()
        sec = int(time.time() - talk["start"])
        self.on_event("TALK", f"{sec}s {talk['stem']}")
        if TALK_TRANSCRIBE:
            threading.Thread(target=self._transcribe, args=(talk["stem"],), daemon=True).start()
        return sec, talk["stem"]

    def _transcribe(self, stem):
        path = os.path.join(TALK_DIR, stem + ".wav")
        try:
            from faster_whisper import WhisperModel
        except Exception:
            print("받아쓰기: faster-whisper가 없어 건너뜀 (pip install faster-whisper)")
            return
        try:
            if self.whisper is None:
                print(f"받아쓰기: 모델 '{TALK_MODEL}' 불러오는 중 (처음엔 내려받음)")
                self.whisper = WhisperModel(TALK_MODEL, device="cpu", compute_type="int8", cpu_threads=2)
            t0 = time.time()
            segs, _ = self.whisper.transcribe(path, language=TALK_LANG, vad_filter=True, beam_size=5,
                                              condition_on_previous_text=False)
            lines = [f"[{int(s.start) // 60:02d}:{int(s.start) % 60:02d}] {s.text.strip()}" for s in segs]
            with open(os.path.join(TALK_DIR, stem + ".txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            print(f"받아쓰기: {stem} — {len(lines)}줄, {time.time() - t0:.0f}초 걸림")
        except Exception as e:
            print(f"받아쓰기 실패: {e}")
