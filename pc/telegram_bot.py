# telegram_bot.py — 텔레그램 봇: 상황 알림을 보내고(push), 명령에 답함
# 표준 라이브러리(urllib)만 사용. 토큰이 없으면 아무것도 하지 않음 (알림은 터미널에만 출력)
#
# 준비: 텔레그램에서 @BotFather → /newbot → 토큰을 pc/telegram_token.txt 에 저장 (또는 환경 변수 TELEGRAM_TOKEN)
#       app.py 실행 후 내 봇에게 /start → 그 대화방이 주인으로 등록되고 이후 알림은 거기로만 감
# 명령: /status /photo /today /yesterday — 기록 보기
#       /talk ~ /done 듣기 모드(녹화·맞장구, 알림 끔) · /peek 둘러보고 사진 · /breathe 같이 숨쉬기
#       /water 물 마셨어요(한 바퀴) · /privacy /back 고개 돌리기·돌아오기 · /later 내일 아침에 알려 줄 일 · /memory 지난 사진
# 알아서 보내는 것: 상황 알림(situation.py) + 맡긴 일(아침) + 오래 못 만났을 때 한마디. 듣기·프라이버시 중엔 알림을 보내지 않음

import os, json, time, uuid, random, threading, queue
import urllib.request, urllib.parse, urllib.error
import cv2
from datetime import date, datetime, timedelta
from config import *
import diary
from behaviors import ANIM_SEC, PEEK_SHOTS
from situation import fmt_dur

LATER_FILE = os.path.join(LIFELOG_DIR, "later.json")   # /later 로 맡긴 일 (git 제외)

HELP = ("📷 Desk Companion — 책상 위에서 당신의 하루를 기록해요\n\n"
        "/talk — 털어놓고 싶을 때. 조용히 듣고 녹화할게요 (끝나면 /done)\n"
        "/peek — 책상 주변을 둘러보고 사진을 보내요\n"
        "/breathe — 같이 숨 고르기 (고개가 올라갈 때 들이쉬고, 내려갈 때 내쉬어요)\n"
        "/water — 물 마셨어요 → 한 바퀴 돌아요\n"
        "/later 할 일 — 내일 아침에 대신 기억해 줄게요\n"
        "/memory — 지난날의 사진 한 장\n"
        "/privacy · /back — 잠깐 고개 돌려 줄게요 · 다시 봐도 돼요\n"
        "/today · /yesterday · /status · /photo — 기록과 지금 모습\n\n"
        "손짓: 흔들기 → 빙글 · 브이 → 찰칵 · 검지로 X → 고개 돌려 줌")
COMMANDS = [("today", "오늘의 기록"), ("talk", "털어놓기 (듣기 모드)"), ("done", "듣기 끝"), ("peek", "둘러보고 사진"),
            ("breathe", "같이 숨 고르기"), ("water", "물 마셨어요"), ("later", "내일 아침에 알려 줄 일"),
            ("memory", "지난날의 사진"), ("privacy", "잠깐 고개 돌리기"), ("back", "다시 봐도 돼요"),
            ("status", "지금 어떤지"), ("photo", "지금 모습 사진"), ("yesterday", "어제의 기록")]

class TelegramBot:
    def __init__(self, st, sit, listener=None):
        self.st, self.sit, self.listener = st, sit, listener
        self.missed_for = None          # 이 시각 이후로 못 만난 것에 대해 이미 "보고 싶어요"를 보냄
        self.started    = time.time()
        self.token   = TELEGRAM_TOKEN
        self.enabled = bool(self.token)
        self.chat    = open(TELEGRAM_CHAT_FILE).read().strip() if os.path.exists(TELEGRAM_CHAT_FILE) else None
        self.outbox  = queue.Queue(maxsize=50)
        self.status  = "off (토큰 없음)" if not self.enabled else "starting"

    def start(self):
        if not self.enabled:
            print("텔레그램: 토큰이 없어 꺼짐 (pc/telegram_token.txt 또는 TELEGRAM_TOKEN)")
            return
        threading.Thread(target=self._poll_loop, daemon=True).start()
        threading.Thread(target=self._send_loop, daemon=True).start()
        threading.Thread(target=self._schedule_loop, daemon=True).start()

    # ── 상황 알림 (vision 스레드에서 호출 → 큐에 넣고 바로 돌아감) ──
    def notify(self, kind, text, photo=None):
        if self.st.talk or time.time() < self.st.privacy_until:   # 듣는 중·고개 돌린 중엔 조용히
            return
        if self.enabled and self.chat:
            try:
                self.outbox.put_nowait((self.chat, text, photo))
            except queue.Full:
                pass

    # ── Bot API ──
    def _api(self, method, fields=None, photo=None, timeout=15):
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        if photo is None:
            data = urllib.parse.urlencode(fields or {}).encode()
            req = urllib.request.Request(url, data=data)
        else:   # 사진은 multipart/form-data
            boundary = uuid.uuid4().hex
            parts = []
            for k, v in (fields or {}).items():
                parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="photo.jpg"\r\n'
                         f'Content-Type: image/jpeg\r\n\r\n'.encode() + photo + b"\r\n")
            parts.append(f"--{boundary}--\r\n".encode())
            req = urllib.request.Request(url, data=b"".join(parts),
                                         headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())["result"]

    def _send(self, chat, text, photo=None):
        if photo is None:
            self._api("sendMessage", {"chat_id": chat, "text": text})
        else:
            if isinstance(photo, str):
                photo = open(photo, "rb").read()
            self._api("sendPhoto", {"chat_id": chat, "caption": text}, photo=photo, timeout=30)

    def _send_loop(self):
        while True:
            chat, text, photo = self.outbox.get()
            for _ in range(3):
                try:
                    self._send(chat, text, photo)
                    break
                except Exception as e:
                    print(f"텔레그램 전송 실패: {e}")
                    time.sleep(3)

    # ── 명령 받기 (long polling) ──
    def _poll_loop(self):
        offset, warned = None, False
        try:
            me = self._api("getMe")
            try:   # 텔레그램 입력창 메뉴에 명령 목록 표시 (실패해도 봇은 동작)
                self._api("setMyCommands", {"commands": json.dumps(
                    [{"command": c, "description": d} for c, d in COMMANDS], ensure_ascii=False)})
            except Exception:
                pass
            self.status = f"@{me['username']}" + ("" if self.chat else " (/start 대기)")
            print(f"텔레그램: @{me['username']} 연결" + ("" if self.chat else " — 봇에게 /start 를 보내면 그 대화방으로 알림"))
        except Exception as e:
            self.status = f"error: {e}"
            print(f"텔레그램: 연결 실패 ({e}) — 네트워크나 토큰을 확인하세요. 계속 다시 시도함")
            if isinstance(e, urllib.error.HTTPError) and e.code == 401:
                return
        while True:
            try:
                params = {"timeout": 25, **({"offset": offset} if offset else {})}
                updates = self._api("getUpdates", params, timeout=35)
                warned = False
                if self.status.startswith("error"):   # 시작할 때 실패했다가 다시 연결됨
                    self.status = "@connected"
            except Exception as e:
                if not warned:
                    print(f"텔레그램 수신 실패: {e} — 재시도")
                    warned = True
                time.sleep(5)
                continue
            for u in updates:
                offset = u["update_id"] + 1
                msg = u.get("message") or {}
                if "text" in msg:
                    try:
                        self._handle(str(msg["chat"]["id"]), msg["text"].strip())
                    except Exception as e:
                        print(f"텔레그램 명령 처리 실패: {e}")

    def _handle(self, chat, text):
        cmd = text.split()[0].split("@")[0].lower()
        if cmd == "/start":
            if self.chat and self.chat != chat:
                self._send(chat, "이 봇은 이미 다른 사람에게 연결돼 있어요.")
                return
            if not self.chat:
                self.chat = chat
                with open(TELEGRAM_CHAT_FILE, "w") as f:
                    f.write(chat)
                self.status = self.status.replace(" (/start 대기)", "")
                print(f"텔레그램: 대화방 {chat} 등록")
            self._send(chat, "연결됐어요! 이제 상황 알림을 여기로 보낼게요.\n\n" + HELP)
            return
        if chat != self.chat:            # 주인 말고는 무시
            return
        if cmd in ("/status", "상태"):
            self._send(chat, self.sit.summary_text())
        elif cmd in ("/photo", "사진"):
            with self.st.lock:
                raw = self.st.raw
            if raw is None:
                self._send(chat, "지금 카메라 화면이 없어요.")
            else:
                self._send(chat, self.sit.summary_text(), cv2.imencode(".jpg", raw)[1].tobytes())
        elif cmd in ("/today", "오늘"):
            photo = self.sit.last_smile_photo()
            self._send(chat, self.sit.diary_text(), photo)
        elif cmd in ("/yesterday", "어제"):
            self._send(chat, self.sit.diary_text(date.today() - timedelta(1)))
        elif cmd in ("/talk", "듣기"):
            if not self.listener or not self.st.mic_name:
                self._send(chat, "지금은 마이크가 안 잡혀요. 웹캠이 꽂혀 있는지 봐 줄래요?")
            elif self.listener.start_talk():
                self._send(chat, "🎙 듣고 있어요. 천천히, 하고 싶은 만큼 말해요.\n그동안은 알림도 안 보낼게요. 다 말했으면 /done")
            else:
                self._send(chat, "이미 듣고 있어요. 다 말했으면 /done")
        elif cmd in ("/done", "끝"):
            r = self.listener.stop_talk() if self.listener else None
            if not r:
                self._send(chat, "지금은 듣기 모드가 아니에요. 털어놓고 싶으면 /talk")
                return
            self._request("DEEP_NOD")
            self._send(chat, f"🫶 {fmt_dur(r[0])} 동안 들려줘서 고마워요. 혼자 다 안고 있지 않아도 돼요.\n"
                             "오늘 이야기는 기록에 잘 넣어 둘게요.")
        elif cmd in ("/peek", "둘러보기"):
            self._peek(chat)
        elif cmd in ("/breathe", "숨"):
            if self._request("BREATHE"):
                self._send(chat, f"🌬 {BREATHE_N}번만 같이 해요. 화면에서 눈을 떼고 저를 봐요.\n"
                                 f"제가 고개를 들 때 {int(BREATHE_IN)}초 들이쉬고, 숙일 때 {int(BREATHE_OUT)}초 내쉬어요.")
        elif cmd in ("/water", "물"):
            self.sit.water()
            self._request("CIRCLE")
            self._send(chat, "💧 잘했어요! 약속대로 한 바퀴 🌀")
        elif cmd in ("/privacy", "비밀"):
            self.st.privacy_until = time.time() + PRIVACY_SEC
            self.sit.log_event("PRIVACY", f"{int(PRIVACY_SEC)}s")
            self._send(chat, f"🙈 {fmt_dur(PRIVACY_SEC)} 동안 고개 돌리고 있을게요. 다 되면 /back")
        elif cmd in ("/back", "돌아와"):
            on = time.time() < self.st.privacy_until
            self.st.privacy_until = 0.0
            self._send(chat, "👀 다시 볼게요!" if on else "계속 보고 있었어요 :)")
        elif cmd in ("/later", "나중에"):
            item = text.split(maxsplit=1)[1].strip() if len(text.split(maxsplit=1)) > 1 else ""
            if not item:
                self._send(chat, "오늘 밤에 다 해결하지 않아도 돼요. 내려놓고 싶은 일 하나만 이렇게 적어 줘요:\n/later 보고서 마무리")
                return
            items = self._later()
            items.append({"text": item, "due": (date.today() + timedelta(1)).isoformat()})
            self._later(items)
            self._send(chat, f"📌 \"{item}\" — 맡았어요. 내일 아침에 알려 줄게요. 오늘은 내려놓아요.")
        elif cmd in ("/memory", "추억"):
            self._memory(chat)
        else:
            self._send(chat, HELP)

    # ── 동작 요청 (control.py가 다음 틱에 실행) ──
    def _request(self, kind):
        if time.time() < self.st.privacy_until:
            return False
        self.st.request = (kind, time.time())
        return True

    def _peek(self, chat):
        if time.time() < self.st.privacy_until:
            self._send(chat, "지금은 고개를 돌리고 있어요. 다시 봐도 되면 /back")
            return
        self._request("PEEK")
        t0 = time.time()
        while self.st.anim_kind != "PEEK" and time.time() - t0 < 1.0:
            time.sleep(0.02)
        if self.st.anim_kind != "PEEK":         # 짐벌이 없거나 바쁨 → 지금 화면만
            with self.st.lock:
                raw = self.st.raw
            if raw is None:
                self._send(chat, "지금 카메라 화면이 없어요.")
            else:
                self._send(chat, "👀 고개는 못 돌렸지만, 지금 보이는 건 이래요.", cv2.imencode(".jpg", raw)[1].tobytes())
            return
        t0, shots = time.time(), []
        for at in PEEK_SHOTS:
            time.sleep(max(0.0, t0 + at - time.time()))
            with self.st.lock:
                if self.st.raw is not None:
                    shots.append(self.st.raw)
        if not shots:
            self._send(chat, "지금 카메라 화면이 없어요.")
            return
        img = cv2.hconcat([cv2.resize(s, (480, 360)) for s in shots])
        self._send(chat, random.choice(["👀 한 바퀴 둘러봤어요. 다 그대로 있어요.",
                                        "👀 책상은 무사해요. 머그컵이 당신을 기다리고 있어요.",
                                        "👀 별일 없어요. 저만 조금 심심했어요."]), cv2.imencode(".jpg", img)[1].tobytes())

    def _memory(self, chat):
        # 일주일 넘게 지난 웃음·브이 사진 하나 (없으면 아무 날이나)
        old, any_ = [], []
        for i in range(1, 400):
            d = date.today() - timedelta(i)
            for p in diary.photos(d):
                if p["kind"] in ("smile", "candid", "then"):
                    (old if i >= 7 else any_).append((d, p))
        pool = old or any_
        if not pool:
            self._send(chat, "아직 꺼내 볼 추억이 없어요. 오늘부터 차곡차곡 모아 둘게요.")
            return
        d, p = random.choice(pool)
        days = (date.today() - d).days
        self._send(chat, f"📸 {days}일 전, {d.month}월 {d.day}일 {p['time']}의 당신이에요. 그때도 잘 해냈어요.",
                   diary.photo_path(p["kind"], p["name"]))

    def _later(self, items=None):
        if items is None:
            try:
                return json.load(open(LATER_FILE, encoding="utf-8"))
            except Exception:
                return []
        os.makedirs(LIFELOG_DIR, exist_ok=True)
        json.dump(items, open(LATER_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # ── 알아서 보내는 것: 맡긴 일(아침), 오래 못 만났을 때 ──
    def _schedule_loop(self):
        while True:
            time.sleep(30)
            if not self.chat:
                continue
            try:
                now = datetime.now()
                items = self._later()
                due = [x for x in items if x["due"] <= now.date().isoformat()]
                if due and (self.sit.present or now.hour >= MORNING_HOUR) and now.hour >= 5:
                    self._later([x for x in items if x not in due])
                    lines = "\n".join(f"• {x['text']}" for x in due)
                    self.outbox.put_nowait((self.chat, f"☀️ 좋은 아침이에요. 어제 맡겨 둔 거예요:\n{lines}\n하나씩만 하면 돼요.", None))
                seen = diary.last_seen()
                if seen and time.time() - seen > MISS_HOURS * 3600 and self.missed_for != seen and not self.sit.present \
                        and time.time() - self.started > 600:     # 앱을 막 켰을 때는 보내지 않음
                    self.missed_for = seen
                    self.outbox.put_nowait((self.chat, "🪑 그냥 알려 주고 싶었어요. 책상 자리 따뜻하게 지키고 있어요.\n"
                                                       "선반 위보다 여기 풍경이 훨씬 좋아요.", None))
            except Exception as e:
                print(f"텔레그램 예약 메시지 실패: {e}")
