# situation.py — 카메라로 본 "지금 상황" 정리: 자리에 있는지, 얼마나 앉아 있었는지, 표정(웃음·졸음·하품)
# vision.py가 매 프레임 update()를 부르고, 일이 생기면 notify(종류, 문장, 사진 경로)로 알림 (→ 텔레그램)
# 모든 이벤트는 lifelog/날짜.csv 에 남김 (라이프로깅)
# 웃음 사진은 바로 보내지 않고, 나중에 자리를 뜰 때 하루 한 장 "선물"로 보냄
# 그 밖의 알림: 화면에 너무 가까이 오래(CLOSE), 고개가 축 처진 채 오래(SLUMP), 물 마시기(WATER)
#
# 표정은 MediaPipe FaceMesh 랜드마크의 비율로 판단. 사람마다 생김새가 달라서
# "평소 값"(baseline, 최근 값들의 중앙값)과 비교해 얼마나 달라졌는지로 판단

import os, time, threading, collections, statistics
from datetime import datetime, date
import cv2
from config import *
import diary

# FaceMesh 랜드마크 번호
EYE_L  = (159, 145, 33, 133)     # 위, 아래, 바깥 끝, 안쪽 끝
EYE_R  = (386, 374, 263, 362)
MOUTH  = (61, 291, 13, 14)       # 왼쪽 끝, 오른쪽 끝, 윗입술 안쪽, 아랫입술 안쪽
CHEEK  = (234, 454)              # 얼굴 너비
VERT   = (10, 152)               # 이마 위 ~ 턱 끝 (얼굴 높이)
NOSE   = 1                       # 코끝

def _d(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5

def face_features(lm, w, h):
    # 랜드마크 → 표정 지표 (모두 얼굴 크기에 대한 비율이라 거리와 무관)
    p = lambda i: (lm.landmark[i].x * w, lm.landmark[i].y * h)
    eye = lambda e: _d(p(e[0]), p(e[1])) / max(_d(p(e[2]), p(e[3])), 1e-6)
    mw  = _d(p(MOUTH[0]), p(MOUTH[1]))
    fh  = max(_d(p(VERT[0]), p(VERT[1])), 1e-6)
    lip_y    = (p(MOUTH[2])[1] + p(MOUTH[3])[1]) / 2
    eye_y    = (p(EYE_L[2])[1] + p(EYE_L[3])[1] + p(EYE_R[2])[1] + p(EYE_R[3])[1]) / 4
    chin_y   = p(VERT[1])[1]
    corner_y = (p(MOUTH[0])[1] + p(MOUTH[1])[1]) / 2
    return {
        "eye":   (eye(EYE_L) + eye(EYE_R)) / 2,                 # 눈 뜬 정도 (세로/가로)
        "open":  _d(p(MOUTH[2]), p(MOUTH[3])) / max(mw, 1e-6),  # 입 벌림 (세로/가로)
        "width": mw / max(_d(p(CHEEK[0]), p(CHEEK[1])), 1e-6),  # 입 너비 / 얼굴 너비
        "lift":  (lip_y - corner_y) / fh,                       # 입꼬리가 입술 가운데보다 올라간 정도
        "pitch": (p(NOSE)[1] - eye_y) / max(chin_y - eye_y, 1e-6),  # 코끝이 눈~턱 사이 어디쯤인지. 고개를 숙이면 커짐
        # 고개 좌우 돌림: 코끝이 두 눈 가운데에서 벗어난 정도 (눈 사이 거리 기준). 정면이면 0 근처
        "yaw":   (p(NOSE)[0] - (p(EYE_L[2])[0] + p(EYE_R[2])[0]) / 2) / max(abs(p(EYE_L[2])[0] - p(EYE_R[2])[0]), 1e-6),
    }

def fmt_dur(sec):
    sec = int(sec)
    h, m = sec // 3600, sec % 3600 // 60
    if h:
        return f"{h}시간 {m}분"
    return f"{m}분" if m else f"{sec}초"

class Hold:
    # 조건이 sec초 이상 계속되면 True. 처음 True가 되는 순간 rising=True
    def __init__(self, sec):
        self.sec, self.t0, self.on = sec, None, False

    def update(self, cond, now):
        self.t0 = (self.t0 or now) if cond else None
        on = self.t0 is not None and now - self.t0 >= self.sec
        rising, self.on = on and not self.on, on
        return rising

class Situation:
    def __init__(self, notify=None):
        self.lock   = threading.Lock()
        self.notify = notify or (lambda kind, text, photo=None: None)
        self.present, self.since, self.last_face, self.away_since = False, None, 0.0, None
        self.next_remind = None
        self.base   = {}                       # 평소 값 (최근 표정 지표의 중앙값)
        self.hist   = collections.deque(maxlen=BASE_SAMPLES)
        self.feats  = None
        self.expr   = "-"
        self.smile, self.closed, self.yawn = Hold(SMILE_HOLD), Hold(DROWSY_SEC), Hold(YAWN_SEC)
        self.yawns  = collections.deque()
        self.sent   = {}                       # 알림 종류별 마지막 전송 시각 (쿨다운)
        self.slow   = collections.deque(maxlen=900)   # 2초마다 (고개 각도) — 30분 평소 자세 (축 처짐 판단)
        self.slow_t = 0.0
        self.slump  = collections.deque()      # (시각, 처졌는지) 최근 SLUMP_MIN분
        self.close_sec, self.close_t = 0.0, None
        self._new_day(date.today())

    def _new_day(self, d):
        self.day = d
        self.today = {"sit_sec": 0.0, "sessions": 0, "smiles": 0, "yawns": 0, "drowsy": 0}
        self.widths = collections.deque(maxlen=3000)   # 오늘 얼굴 상자 너비 (1초마다) — 평소 거리
        self.width_t = 0.0
        self.gifted = False                            # 오늘 웃음 사진 선물을 보냈는지
        self.water_at = WATER_EVERY_MIN * 60           # 오늘 앉은 시간이 이만큼 되면 물 알림

    # ── 기록·알림 ──
    def log_event(self, event, detail=""):
        with self.lock:
            self._log(event, detail)

    def candid(self, raw):
        # 브이 → 셔터 끄덕과 함께 남기는 사진
        with self.lock:
            self._log("CANDID")
            self._save_photo(raw, "candid")

    def water(self):
        # /water: 물 마셨다고 답함 → 다음 알림은 지금부터 WATER_EVERY_MIN 뒤
        with self.lock:
            self._log("WATER")
            self.water_at = self._sat(time.time()) + WATER_EVERY_MIN * 60

    def _sat(self, now):
        return self.today["sit_sec"] + (now - self.since if self.present else 0)

    def _log(self, event, detail=""):
        os.makedirs(LIFELOG_DIR, exist_ok=True)
        path = os.path.join(LIFELOG_DIR, f"{self.day.isoformat()}.csv")
        new = not os.path.exists(path)
        with open(path, "a", encoding="utf-8") as f:
            if new:
                f.write("time,event,detail\n")
            f.write(f"{datetime.now():%H:%M:%S},{event},{detail}\n")
        print(f"[상황] {event} {detail}")

    def _cooled(self, kind, now):
        if now - self.sent.get(kind, -1e9) < COOLDOWN_MIN.get(kind, 0) * 60:
            return False
        self.sent[kind] = now
        return True

    def _save_photo(self, raw, tag):
        folder = os.path.join(LIFELOG_DIR, "photos")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{tag}_{datetime.now():%Y%m%d_%H%M%S}.jpg")
        cv2.imwrite(path, raw)
        return path

    # ── 매 프레임 ──
    def update(self, now, face_seen, feats, raw, hold=False, privacy=False, face_w=0):
        # hold: 짐벌이 일부러 고개를 돌린 동안 — 얼굴이 안 보여도 그대로 자리에 있는 것으로 봄
        # privacy: 프라이버시 중 — 표정·사진을 남기지 않음
        with self.lock:
            if date.today() != self.day:
                if self.present:                      # 자정을 넘기면 오늘 기록은 새로 시작
                    self.today["sit_sec"] += now - self.since
                    self.since = now
                self._new_day(date.today())
            if hold and self.present:
                self.last_face = now
            self._presence(now, face_seen or (hold and self.present))
            if privacy:
                self.expr = "-"
            elif self.present and feats:
                self._expression(now, feats, raw)
            elif not face_seen:
                self.expr = "-"
            if self.present and not hold:
                self._posture(now, face_w)

    def _presence(self, now, face_seen):
        if face_seen:
            self.last_face = now
            if not self.present:
                self.present, self.since = True, now
                self.next_remind = now + SIT_REMIND_MIN * 60
                self.today["sessions"] += 1
                away = f" ({fmt_dur(now - self.away_since)} 만에 돌아옴)" if self.away_since else ""
                self._log("ARRIVE", away.strip(" ()"))
                self.notify("ARRIVE", f"👋 다시 만났네요{away}. 오늘 {self.today['sessions']}번째예요." if self.today["sessions"] > 1
                            else "☀️ 오늘도 반가워요. 오늘 하루도 옆에서 기록할게요.")
        elif self.present and now - self.last_face > AWAY_SEC:
            dur = self.last_face - self.since
            self.present, self.away_since = False, self.last_face
            self.today["sit_sec"] += dur
            self._log("LEAVE", f"{int(dur)}s")
            self.close_sec, self.close_t = 0.0, None
            self.slump.clear()
            gift = self._gift(now)
            if gift:
                self.notify("GIFT", gift[0], gift[1])
            else:
                self.notify("LEAVE", f"🚶 잠깐 자리를 비웠네요. 이번엔 {fmt_dur(dur)} 집중했어요.")
        if self.present and now >= self.next_remind:
            self.next_remind += SIT_REMIND_MIN * 60
            self._log("SIT_LONG", f"{int(now - self.since)}s")
            self.notify("SIT_LONG", f"🧘 벌써 {fmt_dur(now - self.since)}째 앉아 있어요. 잠깐 일어나서 기지개 한번 켜요.")
        if self.present and self._sat(now) >= self.water_at:
            self.water_at = self._sat(now) + WATER_EVERY_MIN * 60
            self._log("WATER_NUDGE")
            self.notify("WATER", "💧 책상에서 잠깐 안부 물어요. 오늘 물 마셨어요?\n지금 한 모금 마시고 /water 라고 보내 주면, 한 바퀴 돌아 줄게요.")

    def _gift(self, now):
        # 오늘 처음 찍힌 웃음 사진 중 GIFT_DELAY_MIN 넘게 지난 것 → (문장, 경로). 하루 한 번
        if self.gifted:
            return None
        for p in diary.photos(self.day):
            if p["kind"] != "smile":
                continue
            t = datetime.strptime(p["name"][6:21], "%Y%m%d_%H%M%S").timestamp()
            if now - t >= GIFT_DELAY_MIN * 60:
                self.gifted = True
                h, m = int(p["time"][:2]), p["time"][3:]
                when = f"{'오전' if h < 12 else '오후'} {h % 12 or 12}:{m}"
                self._log("GIFT", p["name"])
                return (f"🎁 {when}에 웃는 걸 봤어요. 간직하고 싶을 것 같아서 몰래 찍어 뒀어요.",
                        diary.photo_path("smile", p["name"]))
        return None

    def _posture(self, now, face_w):
        # 화면에 너무 가까이 (얼굴이 오늘 평소보다 CLOSE_RATIO배 큼)
        if face_w and now - self.width_t >= 1.0:
            self.width_t = now
            self.widths.append(face_w)
            close = len(self.widths) > 120 and face_w > statistics.median(self.widths) * CLOSE_RATIO
            if close and self.close_t:
                self.close_sec += now - self.close_t
            self.close_t = now if close else None
            if self.close_sec >= CLOSE_REMIND_MIN * 60 and self._cooled("CLOSE", now):
                self.close_sec = 0.0
                self._log("CLOSE")
                self.notify("CLOSE", f"🫣 저기… {fmt_dur(now - self.since)}째 화면에 바짝 붙어 있어요. 보는 제 목이 다 아파요. 잠깐 기지개 켜요.")
        # 축 처짐: 고개가 30분 평소 자세보다 SLUMP_PITCH 넘게 숙여짐이 SLUMP_MIN분 중 80% 이상
        f = self.feats
        if f and now - self.slow_t >= 2.0:
            self.slow_t = now
            self.slow.append(f["pitch"])
            if len(self.slow) >= 60:
                low = f["pitch"] - statistics.median(self.slow) > SLUMP_PITCH or self.expr == "DROWSY"
                self.slump.append((now, low))
                while self.slump and now - self.slump[0][0] > SLUMP_MIN * 60:
                    self.slump.popleft()
                span = self.slump[-1][0] - self.slump[0][0]
                if span >= SLUMP_MIN * 60 * 0.9 and sum(l for _, l in self.slump) >= len(self.slump) * 0.8 \
                        and self._cooled("SLUMP", now):
                    self.slump.clear()
                    self._log("SLUMP")
                    self.notify("SLUMP", "🫂 힘든 하루예요? 아무 말 안 해도 괜찮아요. 저는 그냥 여기 옆에 있을게요.")

    def _expression(self, now, f, raw):
        self.feats = f
        # 평소 값 = 최근 BASE_SAMPLES개의 중앙값. 표정은 잠깐씩이라 중앙값에 거의 안 섞이고,
        # 처음에 이상한 값이 들어가도 시간이 지나면 저절로 바로잡힘
        self.hist.append(f)
        if len(self.hist) < 30:
            self.expr = "calibrating"
            return
        b = self.base = {k: statistics.median(h[k] for h in self.hist) for k in f}

        facing  = abs(f["pitch"] - b["pitch"]) < PITCH_TOL      # 고개를 숙이거나 들면 눈·입 모양이 달라 보여 착각함
        smiling = f["width"] > b["width"] * SMILE_WIDTH and f["lift"] > b["lift"] + SMILE_LIFT and facing
        closed  = f["eye"] < b["eye"] * EYES_CLOSED and facing
        yawning = f["open"] > YAWN_MOUTH

        if self.smile.update(smiling, now):
            self.today["smiles"] += 1
            self._log("SMILE")
            if self._cooled("SMILE", now):           # 사진은 조용히 남겨 두고, 나중에 선물로 (_gift)
                self._save_photo(raw, "smile")
        if self.closed.update(closed, now):
            self.today["drowsy"] += 1
            self._log("DROWSY")
            if self._cooled("DROWSY", now):
                self.notify("DROWSY", "😴 눈이 자꾸 감기는 것 같아요. 잠깐 쉬었다 할까요?")
        if self.yawn.update(yawning, now):
            self.today["yawns"] += 1
            self.yawns.append(now)
            self._log("YAWN")
            while self.yawns and now - self.yawns[0] > YAWN_ALERT_MIN * 60:
                self.yawns.popleft()
            if len(self.yawns) >= YAWN_ALERT_N and self._cooled("YAWNS", now):
                self.notify("YAWNS", f"🥱 최근 {YAWN_ALERT_MIN}분 동안 하품을 {len(self.yawns)}번 했어요. 환기 한번 해요.")

        self.expr = ("YAWN" if self.yawn.on else "DROWSY" if self.closed.on else
                     "SMILE" if self.smile.on else "NEUTRAL")

    # ── 조회 (텔레그램·/status·HUD) ──
    def summary(self):
        with self.lock:
            now = time.time()
            sit = now - self.since if self.present else 0.0
            return {"present": self.present, "sitting_sec": int(sit),
                    "away_sec": int(now - self.away_since) if not self.present and self.away_since else None,
                    "expression": self.expr,
                    "feats": {k: round(v, 3) for k, v in (self.feats or {}).items()},
                    "base":  {k: round(v, 3) for k, v in self.base.items()},
                    "today": dict(self.today, sit_sec=int(self.today["sit_sec"] + sit))}

    def summary_text(self):
        # 오늘 합계는 lifelog CSV에서 계산 (앱을 다시 켜도 이어짐)
        s = self.summary()
        d = diary.day(date.today(), s)
        expr = {"SMILE": "웃고 있어요 😊", "DROWSY": "조금 졸려 보여요 😴", "YAWN": "하품 중이에요 🥱",
                "NEUTRAL": "집중하고 있어요", "calibrating": "얼굴을 익히는 중이에요", "-": ""}[s["expression"]]
        if s["present"]:
            now_line = f"지금 함께 있어요 · {fmt_dur(s['sitting_sec'])}째" + (f" · {expr}" if expr else "")
        elif s["away_sec"] is not None:
            now_line = f"자리를 비운 지 {fmt_dur(s['away_sec'])} 됐어요"
        else:
            now_line = "아직 오늘 자리에 앉은 적이 없어요"
        return f"{now_line}\n\n{d['sentence']}" if d["sessions"] else now_line

    def diary_text(self, d=None):
        # /today 용: 하루 요약 문장 + 숫자 + 흐름
        d = diary.day(d or date.today(), self.summary())
        if not d["sessions"]:
            return d["sentence"]
        lines = [f"📖 {int(d['date'][5:7])}월 {int(d['date'][8:])}일 {d['weekday']}요일", "",
                 d["sentence"], "",
                 f"⏱ 일한 시간  {d['work']} ({d['sessions']}번 앉음 · 가장 길게 {d['longest']})",
                 f"😊 웃음  {d['smiles']}번",
                 f"🕘 {d['first']} 에 시작해서 {d['last']} 까지"]
        if d["drowsy"] or d["yawns"]:
            lines.append(f"😴 졸음 {d['drowsy']}번 · 하품 {d['yawns']}번")
        lines += ["", f"💬 {d['note']['title']}", d["note"]["text"], "", "당신의 하루를 기록했어요."]
        return "\n".join(lines)

    def summary_extra(self):
        with self.lock:
            return {"close_min": int(self.close_sec / 60), "gifted": self.gifted}

    def last_smile_photo(self):
        ps = [p for p in diary.photos(date.today()) if p["kind"] == "smile"]
        return diary.photo_path("smile", ps[-1]["name"]) if ps else None
