# AGENTS.md — 코딩 에이전트용 안내

이 저장소는 웹캠 + Raspberry Pi Pico + 서보 2개로 된 얼굴 추적 짐벌이다. 실제 하드웨어를 움직이므로 아래 규칙을 따를 것.
사람용 설명은 README.md, 배선·설치는 docs/SETUP.md, 구조는 docs/ARCHITECTURE.md.

## 작업 순서 (처음 받은 저장소에서)

모든 명령은 저장소 루트에서. Python은 항상 `.venv/bin/python` (Windows: `.venv\Scripts\python`).

1. `./setup.sh` — `.venv`가 이미 있으면 건너뛰어도 됨
2. `.venv/bin/python pc/tools/check_setup.py` — 출력의 `[FAIL]` 줄마다 적힌 해결법을 따름. 종료 코드 0이면 통과
3. Pico 펌웨어가 안 올라가 있거나 `pico/main.py`를 바꿨으면 `.venv/bin/python pc/tools/upload_pico.py`
4. `.venv/bin/python pc/app.py` — 계속 실행되는 서버. 백그라운드(또는 사용자 터미널)에서 띄우고, 확인은 `curl -s localhost:5001/status`

## 반드시 지킬 것

- **서보를 움직이는 명령은 실행 전에 사용자에게 알릴 것**: `check_setup.py --move`, `upload_pico.py`(리셋 시 90°로 이동), `app.py`, Pico 포트에 직접 쓰는 모든 스크립트. 짐벌 근처에 손이나 물건이 있을 수 있음
- **시리얼 포트는 한 프로그램만 쓸 수 있음**: `app.py`가 실행 중이면 `upload_pico.py`, `check_setup.py`, `mpremote`가 실패함 → 먼저 `app.py`를 끌 것. 끝나면 다시 켤지 사용자에게 물을 것
- **`mpremote`를 포트 없이 쓰지 말 것**: 웹캠도 시리얼 포트(VID 0x0000)를 만들어 자동 선택이 잘못될 수 있음. `upload_pico.py`를 쓰거나 `mpremote connect <Pico 포트>`처럼 지정. Pico 포트는 VID `0x2E8A`
- **설정 동기화**: `pc/config.py`의 `SPRING_STIFF/VMAX/AMAX`, `PAN_MIN/MAX`, `TILT_MIN/MAX`는 `pico/main.py`의 `STIFF/V_MAX/A_MAX`, 같은 이름 값과 같아야 함. 한쪽을 바꾸면 다른 쪽도 바꾸고 `upload_pico.py`로 펌웨어를 다시 올릴 것. `check_setup.py`가 불일치를 `[FAIL]`로 잡음
- **macOS 카메라 권한**: 카메라는 카메라 권한을 받은 터미널 앱에서 실행한 프로세스만 열 수 있음. 에이전트의 셸에서 `not authorized to capture video`가 나오면 코드 문제가 아님 → `check_setup.py --no-camera`로 나머지를 점검하고, 카메라가 필요한 실행은 사용자의 터미널에서 하도록 안내
- **조절 값은 `pc/config.py`에만** 둘 것. 다른 파일에 숫자를 새로 하드코딩하지 말 것
- 사용자의 실험·백업 파일(`.gitignore`에 있는 것)은 지우지 말 것

## 사용자 피드백 → 바꿀 값

| 사용자가 말하는 것 | 바꿀 곳 |
|---|---|
| "좌우(위아래) 방향이 반대" / 얼굴 반대쪽으로 감 | `pc/config.py` `PAN_DIR` / `TILT_DIR` 부호 |
| "따라가는 게 느리다" | `TRACK_K` ↑ (최대 0.9). 그 이상은 `pico/main.py` `STIFF` ↑ + config 동기화 + 펌웨어 업로드 |
| "지나쳤다 돌아온다 / 흔들린다" | `TRACK_K` ↓ (0.6), 또는 `CAM_LAT` ↑ (0.15) |
| "뚝뚝 끊긴다" | `STIFF` ↓ (12). 매끄러운 명령에도 끊기면 기계 문제 — 코드로 해결 안 됨 |
| "원 돌리기/끄덕임을 크게(빠르게)" | `CIRCLE_*`, `NOD_*` |
| "두리번이 너무 빨리(늦게) 시작" | `SEARCH_AFTER` |
| "웹캠 대신 다른 카메라" | 환경 변수 `PREFER_CAM` 또는 `CAM_INDEX` |

## 검증 방법

`app.py` 실행 중 `GET /status`:

```json
{"camera": "HD 4MP WEBCAM", "pico": "connected: /dev/cu.usbmodem1401", "pico_connected": true,
 "mode": "TRACK", "gesture": null, "pan": 92.3, "tilt": 88.0,
 "face_dx": -12, "face_dy": 5, "face_age": 0.04}
```

| 필드 | 정상 |
|---|---|
| `camera` | 웹캠 이름. `""`이면 카메라 없음/재연결 중 (짐벌 정지) |
| `pico_connected` | `true` |
| `mode` | `TRACK` / `ANIM` / `SEARCH` |
| `face_dx`, `face_dy` | 화면 가운데 기준 얼굴 위치(px, 오른쪽·아래가 +). 추적이 맞으면 얼굴이 가만히 있을 때 수십 px 이내로 줄어듦 |
| `face_age` | 마지막 얼굴 감지 후 경과 초. 얼굴이 보이면 0.1 미만 |
| `pan`, `tilt` | Pico에 보낸 목표 각도. 20/160 또는 30/150에 붙어 있으면 방향 부호나 혼 조립 문제 |

- 추적 방향 확인: 0.25초 간격으로 `/status`를 몇 초간 기록해, 얼굴 오차(`face_dx`)가 커질 때 `pan`이 움직이고 오차가 줄어드는지 봄. 오차가 커지기만 하고 `pan`이 한계로 가면 `PAN_DIR` 부호가 반대
- 라이브 뷰(http://localhost:5001)를 브라우저로 열 수 있으면 화면 오른쪽 위 `Mode:` 표시와 얼굴 박스로 확인
- 하드웨어 없이 할 수 있는 검사: `python -m py_compile pc/*.py`, `check_setup.py --no-camera`(Pico 없으면 그 항목만 FAIL)
