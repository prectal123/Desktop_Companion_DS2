# 설치·연결 가이드

[English](../SETUP.md) | **한국어** | [Русский](../ru/SETUP.md) | [Қазақша](../kk/SETUP.md)

## 0. 준비물

| 부품 | 비고 |
|---|---|
| Raspberry Pi Pico (또는 Pico W) | MicroPython 사용 |
| SG90 180° 서보 × 2 | 좌우(Pan) 1개, 위아래(Tilt) 1개 |
| USB 웹캠 | 짐벌 위에 장착. macOS에서는 이름에 `WEBCAM`이 들어간 카메라를 자동으로 찾음 (다르면 `PREFER_CAM`/`CAM_INDEX`, 아래 참고) |
| 5V 외부 전원 (권장) | 서보용. 5V 2A 정도 |
| USB 케이블 2개, 점퍼선 | Pico용 케이블은 **데이터 전송이 되는** 케이블이어야 함 |
| PC | macOS에서 개발·검증됨. Windows/Linux는 이론상 동작하지만 검증 안 됨 |

## 1. 배선

```
 서보 선 색        연결
 ─────────────    ──────────────────────────────────────────
 Pan  주황(신호) → Pico GP14  (19번 핀)
 Tilt 주황(신호) → Pico GP15  (20번 핀)
 두 서보 빨강(+) → 외부 5V (+)        ※ 외부 전원이 없으면 Pico VBUS(40번 핀)
 두 서보 갈색(−) → 외부 5V (−)  ──┐
 Pico GND(38번 핀 등) ────────────┘    ※ GND는 반드시 서로 연결 (공통 접지)
```

- **3V3 핀에 서보 전원을 연결하지 말 것** (힘 부족, Pico 리셋)
- VBUS(USB 5V)로 서보를 돌리면 빠르게 움직일 때 전류가 부족해 Pico가 멈추거나 USB가 끊길 수 있음 → 시연에는 외부 5V 권장
- 핀 번호는 Pico 위에서 USB 단자가 위로 오게 놓았을 때 왼쪽 위가 1번, 오른쪽 위가 40번
- 각도 기준: 서보 90° = 정면. 조립할 때 서보를 90°로 보낸 상태(`upload_pico.py` 직후 또는 `check_setup.py --move`)에서 혼(horn)을 정면 방향으로 끼울 것. 정면이 어긋나 있으면 한쪽으로 금방 한계(좌우 20~160°, 위아래 30~150°)에 걸림

## 2. Pico에 MicroPython 설치 (처음 한 번)

1. https://micropython.org/download/RPI_PICO/ 에서 최신 `.uf2` 다운로드 (Pico W는 `RPI_PICO_W`)
2. Pico의 **BOOTSEL 버튼을 누른 채로** USB를 PC에 꽂음 → `RPI-RP2`라는 드라이브가 나타남
3. `.uf2` 파일을 그 드라이브에 끌어다 놓으면 자동으로 재시작되며 설치 끝
4. 확인: `.venv/bin/python -m mpremote devs` 에 `2e8a`가 들어간 줄이 보이면 성공

## 3. PC 환경

### macOS / Linux

```bash
./setup.sh                                     # .venv 생성 + pc/requirements.txt 설치
.venv/bin/python pc/tools/check_setup.py       # 점검
.venv/bin/python pc/tools/upload_pico.py       # 펌웨어 업로드 (Pico 연결 상태에서)
.venv/bin/python pc/app.py                     # 실행
```

- Python 3.9~3.12 필요 (mediapipe 제약). 3.11 권장. 없으면 macOS: `brew install python@3.11`
- **macOS 카메라 권한**: 처음 실행할 때 터미널 앱(Terminal, iTerm, VS Code 등)에 카메라 접근 허용 창이 뜸. 놓쳤으면 시스템 설정 → 개인정보 보호 및 보안 → 카메라 에서 해당 앱을 켜고 앱을 다시 시작
- Linux: 시리얼 포트 권한이 없으면 `sudo usermod -aG dialout $USER` 후 재로그인

### Windows

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r pc\requirements.txt
.venv\Scripts\python pc\tools\check_setup.py
.venv\Scripts\python pc\tools\upload_pico.py
.venv\Scripts\python pc\app.py
```

- Windows에서는 카메라 이름으로 고르지 않고 0번 카메라를 씀. 노트북 내장 카메라가 0번이면 웹캠 번호를 지정: `$env:CAM_INDEX=1` 후 실행

## 4. 환경 변수 (선택)

| 변수 | 기본값 | 용도 |
|---|---|---|
| `PREFER_CAM` | `WEBCAM` | (macOS) 이름에 이 문자열이 들어간 카메라만 사용. 예: `PREFER_CAM=FaceTime` |
| `CAM_INDEX` | 없음 | 이름 대신 카메라 번호로 지정 (모든 OS). 예: `CAM_INDEX=1` |
| `PICO_PORT` | 자동 (VID 0x2E8A) | Pico 포트를 직접 지정. 예: `/dev/cu.usbmodem1401`, `COM5` |
| `PORT` | `5001` | 웹 서버 포트 |

macOS 카메라 이름 확인: `system_profiler SPCameraDataType`

## 5. 동작 확인 순서

1. `check_setup.py`가 모두 `[OK]`
2. `check_setup.py --move` → 서보가 정면 → 좌우 → 위아래로 10°씩 움직임
3. `app.py` 실행 후 http://localhost:5001 에서 얼굴에 초록 박스, 오른쪽 위 `Mode: TRACK`
4. 얼굴을 화면 한쪽으로 옮기면 짐벌이 따라가 얼굴이 가운데로 옴
   - 반대로 도망가면 `pc/config.py`의 `PAN_DIR`(좌우) 또는 `TILT_DIR`(위아래) 부호를 바꿈
5. 손바닥 흔들기 → `Mode: ANIM` + 원 돌리기 / 브이 → 끄덕임 / 얼굴을 가리면 2초 뒤 `Mode: SEARCH`

## 6. 문제 해결

| 증상 | 원인·해결 |
|---|---|
| `[FAIL] 카메라 열기 실패 — 카메라 권한 없음` | 3절의 macOS 카메라 권한 참고 |
| `[FAIL] 이름에 'WEBCAM'이 들어간 카메라가 없음` | 웹캠 연결 확인. 이름이 다르면 `PREFER_CAM`을 이름 일부로 지정 |
| 라이브 뷰가 자꾸 멈춤, 터미널에 `카메라 끊김` 반복 | 웹캠 USB 접촉 불량. 짐벌이 움직일 때 케이블이 흔들리지 않게 고정, 허브 대신 PC에 직접 연결. 다시 붙으면 자동 복구 |
| `Pico 포트 없음` | 데이터 케이블인지, MicroPython이 설치됐는지 확인 (2절) |
| `Resource busy` / `failed to access` | 다른 프로그램(app.py, Thonny, 다른 터미널)이 Pico 포트를 쓰는 중 → 끄기 |
| `could not enter raw repl` | Pico USB를 뽑았다 다시 꽂고 재시도 |
| 짐벌이 갑자기 안 움직임 (상태는 `connected`) | 서보 전류로 Pico가 멈춤. `app.py` 종료 → Pico 다시 꽂기 → 다시 실행. 자주 생기면 외부 5V 전원 |
| 한쪽으로 끝까지 가서 안 돌아옴 | 방향 부호(`PAN_DIR`/`TILT_DIR`)가 반대이거나, 혼이 정면에 맞게 안 끼워짐 (1절) |
| 움직임이 뚝뚝 끊김 | 매끄러운 명령에도 끊기면 기계 문제(회전판 마찰, 축 어긋남, 무게 쏠림, 서보 기어 손상) |
| 목표를 지나쳐 흔들림 | `pc/config.py`의 `TRACK_K`를 0.6으로 |
