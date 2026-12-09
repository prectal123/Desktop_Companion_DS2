# telegram_bot.py — 텔레그램 봇: 상황 알림을 보내고(push), 명령에 답함
# 표준 라이브러리(urllib)만 사용. 토큰이 없으면 아무것도 하지 않음 (알림은 터미널에만 출력)
#
# 준비: 텔레그램에서 @BotFather → /newbot → 토큰을 pc/telegram_token.txt 에 저장 (또는 환경 변수 TELEGRAM_TOKEN)
#       app.py 실행 후 내 봇에게 /start → 그 대화방이 주인으로 등록되고 이후 알림은 거기로만 감
# 명령: /status 지금 상황 · /photo 지금 사진 · /today 오늘 기록 · /help

import os, json, time, uuid, threading, queue
import urllib.request, urllib.parse, urllib.error
import cv2
from config import TELEGRAM_TOKEN, TELEGRAM_CHAT_FILE

HELP = ("📷 Desk Companion\n"
        "/status — 지금 상황 (자리·앉은 시간·표정)\n"
        "/photo — 지금 카메라 사진\n"
        "/today — 오늘 기록\n"
        "알림: 자리에 앉음/떠남, 오래 앉아 있음, 웃음(사진), 졸음, 잦은 하품")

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
            self.status = f"@{me['username']}" + ("" if self.chat else " (/start 대기)")
            print(f"텔레그램: @{me['username']} 연결" + ("" if self.chat else " — 봇에게 /start 를 보내면 그 대화방으로 알림"))
        except Exception as e:
            self.status = f"error: {e}"
            print(f"텔레그램: 연결 실패 ({e}) — 토큰을 확인하세요")
            if isinstance(e, urllib.error.HTTPError) and e.code == 401:
                return
        while True:
            try:
                params = {"timeout": 25, **({"offset": offset} if offset else {})}
                updates = self._api("getUpdates", params, timeout=35)
                warned = False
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
            lines = self.sit.today_log()
            log = "\n".join(l.replace(",", " ", 2) for l in lines) or "(아직 기록 없음)"
            self._send(chat, f"{self.sit.summary_text()}\n\n최근 기록:\n{log}")
        else:
            self._send(chat, HELP)
