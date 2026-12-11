# telegram_bot.py — 텔레그램 봇: 상황 알림을 보내고(push), 명령에 답함
# 표준 라이브러리(urllib)만 사용. 토큰이 없으면 아무것도 하지 않음 (알림은 터미널에만 출력)
#
# 준비: 텔레그램에서 @BotFather → /newbot → 토큰을 pc/telegram_token.txt 에 저장 (또는 환경 변수 TELEGRAM_TOKEN)
#       app.py 실행 후 내 봇에게 /start → 그 대화방이 주인으로 등록되고 이후 알림은 거기로만 감
# 명령: /status 지금 상황 · /photo 지금 사진 · /today 오늘 기록 · /yesterday 어제 기록 · /help

import os, json, time, uuid, threading, queue
import urllib.request, urllib.parse, urllib.error
import cv2
from datetime import date, timedelta
from config import TELEGRAM_TOKEN, TELEGRAM_CHAT_FILE

HELP = ("📷 Desk Companion — 책상 위에서 당신의 하루를 기록해요\n\n"
        "/status — 지금 어떤지\n"
        "/photo — 지금 모습 사진\n"
        "/today — 오늘의 기록 (웃은 횟수·일한 시간·오늘 웃는 사진)\n"
        "/yesterday — 어제의 기록\n\n"
        "알림: 자리에 앉음/떠남, 오래 앉아 있음, 웃는 순간(사진), 졸음, 잦은 하품")

class TelegramBot:
    def __init__(self, st, sit):
        self.st, self.sit = st, sit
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

    # ── 상황 알림 (vision 스레드에서 호출 → 큐에 넣고 바로 돌아감) ──
    def notify(self, kind, text, photo=None):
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
                self._api("setMyCommands", {"commands": json.dumps([
                    {"command": "today", "description": "오늘의 기록"}, {"command": "status", "description": "지금 어떤지"},
                    {"command": "photo", "description": "지금 모습 사진"}, {"command": "yesterday", "description": "어제의 기록"}])})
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
        else:
            self._send(chat, HELP)
