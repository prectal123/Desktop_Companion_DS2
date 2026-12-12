# diary.py — lifelog/날짜.csv 와 사진을 읽어 "하루 기록"으로 정리 (웹 대시보드·텔레그램이 같이 씀)
# 앱을 껐다 켜도 기록이 이어지도록, 오늘 합계도 메모리가 아니라 CSV에서 다시 계산함

import os, re, csv, glob, calendar, collections
from datetime import datetime, date, timedelta
from config import LIFELOG_DIR, SAVE_DIR, AWAY_SEC, NOTE_TIRED_N, NOTE_LONG_WORK_H, NOTE_NO_BREAK_H, NOTE_SMILES, NOTE_LATE_HOUR

PHOTO_DIR = os.path.join(LIFELOG_DIR, "photos")
TALK_DIR  = os.path.join(LIFELOG_DIR, "talks")
# smile 웃음 · candid 브이 셔터 · snap 웹에서 남긴 사진 · then 직접 넣어 둔 옛날 사진 (그때 vs 지금 데모용)
_PHOTO_RE = re.compile(r"^(smile|candid|snap|then)_(\d{8})_(\d{6})\.jpg$")

def fmt_dur(sec):
    sec = int(sec)
    h, m = sec // 3600, sec % 3600 // 60
    if h:
        return f"{h}시간 {m}분" if m else f"{h}시간"
    return f"{m}분" if m else (f"{sec}초" if sec else "0분")

def _secs(hms):
    h, m, s = map(int, hms.split(":"))
    return h * 3600 + m * 60 + s

def _hms(sec):
    sec = max(0, int(sec))
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}"

def events(d):
    path = os.path.join(LIFELOG_DIR, f"{d.isoformat()}.csv")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [{"t": _secs(r["time"]), "time": r["time"][:5], "event": r["event"], "detail": r.get("detail") or ""}
                for r in csv.DictReader(f) if r.get("time")]

def sessions(evs, open_until=None):
    # 자리에 있던 구간 [(시작초, 끝초)]. LEAVE의 detail은 앉아 있던 초("123s"), 기록 시각은 마지막으로 본 때 + AWAY_SEC
    # 앱이 꺼져 LEAVE가 없는 ARRIVE는 다음 ARRIVE 전 마지막 기록까지로 침
    out, start, last = [], None, None
    for e in evs:
        if e["event"] == "ARRIVE":
            if start is not None:
                out.append((start, max(start, last)))
            start = last = e["t"]
        elif e["event"] == "LEAVE":
            end = e["t"] - AWAY_SEC
            dur = e["detail"].rstrip("s")
            s = start if start is not None else end - (int(dur) if dur.isdigit() else 0)
            out.append((s, max(s, end)))
            start = None
        elif start is not None:
            last = e["t"]
    if start is not None:
        out.append((start, open_until if open_until is not None else max(start, last)))
    return out

def photos(d):
    key = d.strftime("%Y%m%d")
    found = []
    for folder in (PHOTO_DIR, SAVE_DIR):
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            m = _PHOTO_RE.match(name)
            if m and m.group(2) == key and (m.group(1) == "snap") == (folder == SAVE_DIR):
                t = m.group(3)
                found.append({"name": name, "kind": m.group(1), "time": f"{t[:2]}:{t[2:4]}",
                              "url": f"/photo/{m.group(1)}/{name}"})
    return sorted(found, key=lambda p: p["name"][-10:])

def day(d, live=None):
    # live: 오늘이고 지금 자리에 있으면 Situation.summary() — 진행 중인 구간을 지금까지로 계산
    evs = events(d)
    now_sec = None
    if d == date.today() and live and live.get("present"):
        n = datetime.now()
        now_sec = n.hour * 3600 + n.minute * 60 + n.second
    segs = sessions(evs, now_sec)
    count = lambda k: sum(1 for e in evs if e["event"] == k)
    work = sum(b - a for a, b in segs)
    ps = photos(d)
    tk = talks(d)
    return {
        "date": d.isoformat(),
        "weekday": "월화수목금토일"[d.weekday()],
        "work_sec": int(work), "work": fmt_dur(work),
        "sessions": len(segs),
        "longest": fmt_dur(max((b - a for a, b in segs), default=0)),
        "first": _hms(segs[0][0]) if segs else None,
        "last": _hms(segs[-1][1]) if segs else None,
        "smiles": count("SMILE"), "yawns": count("YAWN"), "drowsy": count("DROWSY"),
        "segments": [[a, b] for a, b in segs],
        "events": [{k: e[k] for k in ("time", "event", "detail")} for e in evs],
        "photos": ps,
        "strip": strip(ps),
        "badges": {"waves": count("WAVE"), "candids": count("CANDID"), "waters": count("WATER"),
                   "talks": len(tk), "talk_sec": sum(t["sec"] for t in tk)},
        "talks": tk,
        "mood": mood(count("SMILE"), count("DROWSY") + count("YAWN") + count("SLUMP")),
        "sentence": sentence(d, work, count("SMILE"), len(segs)),
        "note": note(d, evs, segs, work),
    }

def talks(d):
    # /talk 로 이야기한 기록: [{"time", "sec", "stem", "transcript": 있는지}]
    out = []
    for e in events(d):
        if e["event"] == "TALK":
            sec, _, stem = e["detail"].partition(" ")
            out.append({"time": e["time"], "sec": int(sec.rstrip("s") or 0), "stem": stem,
                        "transcript": os.path.exists(os.path.join(TALK_DIR, stem + ".txt"))})
    return out

def strip(ps, n=3):
    # 하루 사진 띠: 브이·웃음 사진을 우선, 하루에 고르게 퍼지게 n장
    pick = [p for p in ps if p["kind"] in ("candid", "smile")] or ps
    if len(pick) <= n:
        return pick
    return [pick[round(i * (len(pick) - 1) / (n - 1))] for i in range(n)]

def mood(smiles, tired):
    # 0(지침)~1(웃음 많음). 기록이 적으면 0.5 근처
    return round((smiles + 1) / (smiles + tired + 2), 2)

def last_seen():
    # 가장 최근 기록 시각 (최근 30일 안). 없으면 None
    for i in range(30):
        d = date.today() - timedelta(i)
        evs = events(d)
        if evs:
            return datetime.combine(d, datetime.min.time()).timestamp() + evs[-1]["t"]
    return None

def then_and_now(d):
    # 그때 vs 지금: 그날 사진 한 장 + 약 한 달 전(28~60일 전 중 가장 가까운 날) 사진 한 장
    # 한 달 전 기록이 없으면 직접 넣어 둔 then_*.jpg(옛날 사진) 중 가장 최근 것
    def pick(day):
        ps = photos(day)
        best = [p for p in ps if p["kind"] in ("candid", "smile")] or ps
        return dict(best[len(best) // 2], date=day.isoformat()) if best else None
    now = pick(d)
    then = None
    for i in range(28, 61):
        then = pick(d - timedelta(i))
        if then:
            break
    if not then and os.path.isdir(PHOTO_DIR):
        olds = sorted(n for n in os.listdir(PHOTO_DIR) if n.startswith("then_") and _PHOTO_RE.match(n))
        if olds:
            n = olds[-1]
            then = {"name": n, "kind": "then", "url": f"/photo/then/{n}",
                    "date": f"{n[5:9]}-{n[9:11]}-{n[11:13]}", "time": f"{n[14:16]}:{n[16:18]}"}
    return {"then": then, "now": now}

def sentence(d, work, smiles, n):
    when = "오늘은" if d == date.today() else ("어제는" if d == date.today() - timedelta(1) else f"{d.month}월 {d.day}일에는")
    if not n:
        return "오늘은 아직 만나지 못했어요." if d == date.today() else f"{when} 책상 앞에서 만나지 못했어요."
    if work < 60 and not smiles:
        return "오늘도 반가워요. 지금부터 기록할게요." if d == date.today() else f"{when} 잠깐 들렀어요."
    smile = f"{smiles}번 웃었고" if smiles else "웃음은 못 봤지만"
    return f"{when} {smile}, {fmt_dur(work)} 일했어요."

def note(d, evs, segs, work):
    # 하루를 종합한 한마디: {"tone": 색 종류, "title": 제목, "text": 본문}
    # 앞에 있는 조건일수록 우선. 숫자 기준은 config.py의 NOTE_*
    today = d == date.today()
    smiles = sum(1 for e in evs if e["event"] == "SMILE")
    tired_evs = [e for e in evs if e["event"] in ("DROWSY", "YAWN")]
    longest = max((b - a for a, b in segs), default=0)
    last_h = segs[-1][1] / 3600 if segs else 0
    if not segs:
        return {"tone": "quiet", "title": "기다리고 있었어요",
                "text": "책상 위에서 오늘도 당신을 기다리고 있어요." if today else "이날은 만나지 못했어요. 어디선가 잘 지냈길."}
    if len(tired_evs) >= NOTE_TIRED_N and len(tired_evs) * 2 > smiles:   # 웃음이 훨씬 많았으면 지친 날로 보지 않음
        hours = collections.Counter(int(e["time"][:2]) for e in tired_evs)
        h = hours.most_common(1)[0][0]
        return {"tone": "tired", "title": "조금 지쳐 보였어요",
                "text": f"{h}시쯤 가장 힘들어 보였어요. 졸음과 하품이 {len(tired_evs)}번. "
                        + ("오늘은 무리하지 말고 일찍 쉬어요." if today else "그래도 끝까지 자리를 지켰어요.")}
    if longest >= NOTE_NO_BREAK_H * 3600:
        return {"tone": "care", "title": "한 번도 안 일어났어요",
                "text": f"한 번에 {fmt_dur(longest)} 동안 앉아 있었어요. 다음엔 중간에 물 한 잔 마시고 와요."}
    if work >= NOTE_LONG_WORK_H * 3600:
        if smiles >= NOTE_SMILES // 2:
            return {"tone": "warm", "title": "바빴지만 웃었던 날",
                    "text": f"{fmt_dur(work)} 일하면서도 {smiles}번 웃었어요. 좋은 하루였어요."}
        return {"tone": "care", "title": "오래 버텼어요",
                "text": f"{fmt_dur(work)}이나 책상 앞에 있었어요. 오늘은 스스로를 칭찬해 줘요."}
    if smiles >= NOTE_SMILES:
        return {"tone": "joy", "title": "웃음이 많은 날",
                "text": f"웃는 얼굴을 {smiles}번 봤어요. 그 모습, 다 기억해 둘게요."}
    if last_h >= NOTE_LATE_HOUR:
        return {"tone": "quiet", "title": "늦게까지 함께했어요",
                "text": "밤이 깊었어요. 남은 건 내일의 당신에게 맡기고 푹 자요."}
    if work < 3600:
        return {"tone": "quiet", "title": "잠깐 들른 날",
                "text": "짧게 만났지만 반가웠어요." + (" 조금 더 있다 가요." if today else "")}
    if smiles:
        return {"tone": "warm", "title": "잔잔한 하루",
                "text": f"{smiles}번의 웃음이 있었던 차분한 하루였어요. 오늘도 곁에 있었어요."}
    return {"tone": "warm", "title": "묵묵히 해낸 하루",
            "text": "웃을 틈은 없었지만 묵묵히 해냈어요. 오늘도 곁에서 지켜봤어요."}

def month(y, m):
    # 달력: 날짜별 일한 시간·웃음 수 (기록 있는 날만)
    days = {}
    for i in range(1, calendar.monthrange(y, m)[1] + 1):
        d = date(y, m, i)
        evs = events(d)
        if not evs and not photos(d):
            continue
        segs = sessions(evs)
        c = collections.Counter(e["event"] for e in evs)
        days[d.isoformat()] = {"work_sec": int(sum(b - a for a, b in segs)), "smiles": c["SMILE"],
                               "mood": mood(c["SMILE"], c["DROWSY"] + c["YAWN"] + c["SLUMP"])}
    return {"year": y, "month": m, "first_weekday": date(y, m, 1).weekday(),
            "days_in_month": calendar.monthrange(y, m)[1], "days": days}

def photo_path(kind, name):
    # /photo/<kind>/<name> → 실제 파일 경로. 이름 형식이 맞는 것만 허용 (다른 파일 접근 방지)
    if not _PHOTO_RE.match(name) or not name.startswith(kind + "_"):
        return None
    folder = SAVE_DIR if kind == "snap" else PHOTO_DIR
    path = os.path.join(folder, name)
    return path if os.path.exists(path) else None
