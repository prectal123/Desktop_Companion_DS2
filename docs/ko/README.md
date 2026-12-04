# Life Logging Desk Companion

[English](../../README.md) | **한국어** | [Русский](../ru/README.md) | [Қазақша](../kk/README.md)

얼굴을 따라 고개를 돌리고, 손 제스처에 반응하는 2축 짐벌 데스크 컴패니언 (제품디자인 프로젝트 프로토타입)

- PC가 웹캠 영상에서 얼굴·손을 인식하고, 목표 각도를 USB 시리얼로 Raspberry Pi Pico에 보냄
- Pico가 SG90 서보 2개(좌우 Pan, 위아래 Tilt)를 부드럽게 움직임
- 브라우저에서 라이브 뷰 확인

| 상황 | 반응 |
|---|---|
| 얼굴이 보임 | 얼굴을 화면 가운데에 두도록 따라감 |
| ✋ 손바닥 펴고 좌우로 흔들기 | 고개를 원형으로 두 바퀴 → 원래 위치로 |
| ✌️ 브이 0.6초 유지 | 끄덕끄덕 두 번 → 원래 위치로 |
| 얼굴을 2초 이상 놓침 | 제자리에서 두리번 → 얼굴이 잡히면 다시 따라감 |

> 코딩 에이전트는 [AGENTS.md](../../AGENTS.md)를 먼저 읽을 것

## 빠른 시작

모든 명령은 **저장소 루트**에서 실행. 처음이면 1~4를 순서대로, 이후에는 4만.

**1. 설치** (macOS / Linux. Windows는 [docs/SETUP.md](SETUP.md#windows))

```bash
./setup.sh
```

**2. 점검** — 패키지, 설정, 카메라, Pico 연결을 확인하고 `[OK]/[WARN]/[FAIL]`로 출력

```bash
.venv/bin/python pc/tools/check_setup.py
```

**3. Pico 펌웨어 올리기** — 처음 한 번, 또는 `pico/main.py`를 바꿨을 때. Pico에 MicroPython이 있어야 함 ([설치법](SETUP.md#2-pico에-micropython-설치-처음-한-번))

```bash
.venv/bin/python pc/tools/upload_pico.py
```

**4. 실행**

```bash
.venv/bin/python pc/app.py
```

- 라이브 뷰: http://localhost:5001 (같은 Wi‑Fi의 다른 기기에서는 `http://<이 PC의 IP>:5001`)
- 상태 JSON: http://localhost:5001/status
- 종료: `Ctrl+C`

웹캠 없이 내장 카메라로 인식만 시험: `PREFER_CAM=FaceTime .venv/bin/python pc/app.py`
(내장 카메라는 짐벌에 달려 있지 않으므로 Pan/Tilt 값이 한계까지 가는 게 정상)

## 설치해야 하는 것

| 어디에 | 무엇을 | 어떻게 |
|---|---|---|
| PC | Python 3.9~3.12 (3.11 권장) | macOS: `brew install python@3.11`, Windows: python.org |
| PC | 파이썬 패키지 (`pc/requirements.txt`) | `./setup.sh`가 저장소 안 `.venv`에 설치 |
| Pico | MicroPython | `.uf2` 파일 복사 ([docs/SETUP.md](SETUP.md#2-pico에-micropython-설치-처음-한-번)) |
| Pico | 펌웨어 `pico/main.py` | `pc/tools/upload_pico.py` |
| macOS | 터미널 앱의 카메라 권한 | 처음 실행할 때 뜨는 창에서 허용 |

Thonny 같은 별도 프로그램은 필요 없음. Pico 업로드는 `mpremote`(패키지에 포함)로 함.

## 환경·연결을 이렇게 처리했음

### 라이브러리 버전

`pc/requirements.txt`의 버전은 실제로 동작을 확인한 조합으로 **고정**해 둠. 임의로 올리지 말 것.

| 패키지 | 쓰는 곳 | 주의한 점 |
|---|---|---|
| `mediapipe==0.10.21` | 손 인식 (`mp.solutions.hands`) | Python **3.9~3.12만** 지원 → Python 버전 제한의 원인. 예전 방식 API(`mp.solutions`)를 쓰므로 버전을 바꾸면 동작이 달라질 수 있음 |
| `numpy==1.26.4` | 프레임 배열 | mediapipe 0.10.21이 `numpy<2`를 요구함. numpy 2.x가 깔리면 mediapipe가 import 단계에서 깨짐 |
| `opencv-contrib-python==4.10.0.84` | 카메라 열기, 얼굴 인식(`FaceDetectorYN` + `yunet.onnx`), 화면 그리기 | mediapipe가 `opencv-contrib-python`을 요구하므로 그것 하나만 버전 고정. 고정하지 않으면 최신판이 깔리고, `opencv-python`까지 따로 설치하면 `cv2`가 두 벌 생겨 어느 쪽이 쓰일지 불분명해짐 → **`opencv-python`을 따로 설치하지 말 것** |
| `Flask` | 라이브 뷰 웹 서버 | — |
| `pyserial` | Pico와 USB 시리얼 통신, Pico 포트 찾기 | — |
| `mpremote` | Pico에 펌웨어 업로드 | Thonny가 Pico 포트를 잡고 있으면 실패 |

- 시스템 Python이 아니라 **저장소 안 `.venv`**(가상환경)에 설치함. 다른 프로젝트의 패키지 버전과 섞이지 않게 하려는 것
- 얼굴 인식 모델 `pc/yunet.onnx`는 저장소에 포함되어 있어 따로 받을 필요 없음 (228KB, MIT License)

### 웹캠과 내장 카메라 구분

노트북에는 내장 카메라가 있고, 짐벌에 달린 건 USB 웹캠임. **내장 카메라 영상으로 짐벌을 움직이면 아무리 돌려도 얼굴이 가운데로 오지 않아 한계까지 돌아가 버림** → 반드시 웹캠만 써야 함.

- 문제: OpenCV는 카메라를 이름이 아니라 **번호(0, 1, …)로만** 엶. 번호는 연결 순서·USB 상태에 따라 바뀜
- macOS에서 한 방법 (`pc/camera_worker.py`)
  1. `system_profiler SPCameraDataType -json`으로 카메라 **이름**과 고유 ID 목록을 얻음
  2. OpenCV(AVFoundation)는 카메라 번호를 **고유 ID 문자열 순서**로 매기므로, 목록을 고유 ID로 정렬하면 "번호 → 이름" 대응이 나옴
  3. 이름에 `WEBCAM`(설정 `PREFER_CAM`)이 들어간 카메라의 번호로 엶
  4. 웹캠이 없으면 **내장 카메라로 넘어가지 않고** 웹캠이 다시 나타날 때까지 0.5초마다 재시도. 그동안 짐벌은 멈춤
- Windows/Linux: 이름을 얻는 방법이 다르므로 이름으로 고르지 않음. 0번 카메라를 쓰고, 웹캠이 다른 번호면 `CAM_INDEX=1`처럼 직접 지정
- 다른 카메라로 시험하고 싶으면 `PREFER_CAM=FaceTime`(이름 일부) 또는 `CAM_INDEX=<번호>`

### 웹캠이 끊겼다 다시 붙을 때

- 웹캠 USB 접촉이 불안정하면(짐벌이 움직일 때 케이블이 흔들리는 등) 수시로 끊겼다 붙음
- macOS는 한 번 실행된 프로세스 안에서는 카메라 목록을 새로 고치지 않아, **같은 프로세스로는 다시 꽂힌 웹캠을 열 수 없음**. `cap.read()`가 영원히 멈추기도 함
- 그래서 카메라는 **별도 자식 프로세스(`camera_worker.py`)**가 읽고, 메인 프로그램은 0.5초간 프레임이 안 오면 그 프로세스를 죽이고 새로 띄움 → 다시 꽂히면 몇 초 안에 자동 복구

### Pico 포트 구분

- Pico는 USB 시리얼 포트로 보임 (macOS `/dev/cu.usbmodemXXXX`, Windows `COMx`)
- 그런데 **이 웹캠도 시리얼 포트를 하나 만듦** (같은 `usbmodem` 이름). 이름으로 고르면 웹캠 포트에 명령을 보낼 수 있음
- 그래서 포트 이름이 아니라 **USB 제조사 ID(VID `0x2E8A` = Raspberry Pi)**로 Pico를 찾음 (`pc/devices.py`). 직접 지정하려면 `PICO_PORT`
- 시리얼 포트는 한 번에 한 프로그램만 쓸 수 있음. `app.py`를 켠 채로 펌웨어 업로드·Thonny를 쓰면 실패함

## 문서

| 문서 | 내용 |
|---|---|
| [docs/SETUP.md](SETUP.md) | 준비물, 배선, MicroPython 설치, OS별 설정, 문제 해결 |
| [docs/ARCHITECTURE.md](../ARCHITECTURE.md) (영어) | 코드 구조, 데이터 흐름, 시리얼 프로토콜, 모드 전환, 지연 보정 |
| [AGENTS.md](../../AGENTS.md) (영어) | 코딩 에이전트용 작업 규칙과 검증 방법 |

이 문서는 영어 원문 [README.md](../../README.md)의 번역. 내용이 다르면 영어가 기준

## 파일

```
setup.sh              가상환경(.venv) 생성 + 패키지 설치
pc/
  app.py              실행 파일: 스레드 시작 + 웹 서버 (/, /video, /status, /snap)
  config.py           조절 가능한 값 전부 (방향, 속도, 동작 크기, 포트 …)
  vision.py           카메라 루프: 얼굴·손 인식, 제스처 판별, 화면 표시
  control.py          제어 루프: 모드 전환(추적·동작·두리번), 지연 보정, Pico 전송
  behaviors.py        제스처 판별 규칙 + 동작 모양(원 돌리기·끄덕임·두리번)
  devices.py          카메라·Pico 연결 (끊기면 자동 재연결)
  camera_worker.py    카메라 전담 자식 프로세스
  state.py            스레드 간 공유 값
  yunet.onnx          얼굴 인식 모델 (OpenCV Zoo YuNet, MIT License)
  tools/
    check_setup.py    환경·연결 점검
    upload_pico.py    Pico 펌웨어 업로드
pico/
  main.py             Pico 펌웨어 (MicroPython)
```
