# Life Logging Desk Companion

얼굴을 따라 고개를 돌리고, 손 제스처에 반응하는 2축 짐벌 데스크 컴패니언 (제품디자인 프로젝트 프로토타입)

- PC(macOS)가 웹캠 영상에서 얼굴·손을 인식하고, 목표 각도를 USB로 Pico에 보냄
- Pico가 서보 2개(좌우 Pan, 위아래 Tilt)를 부드럽게 움직임
- 브라우저에서 라이브 뷰 확인

## 동작

| 상황 | 반응 |
|---|---|
| 얼굴이 보임 | 얼굴을 화면 가운데에 두도록 따라감 |
| ✋ 손바닥 펴고 좌우로 흔들기 | 고개를 원형으로 두 바퀴 빙빙 → 원래 위치로 |
| ✌️ 브이 0.6초 유지 | 끄덕끄덕 두 번 → 원래 위치로 |
| 얼굴을 2초 이상 놓침 | 제자리에서 두리번 → 얼굴이 잡히면 다시 따라감 |

라이브 뷰 오른쪽 위에 현재 모드가 표시됨: `TRACK`(추적) / `ANIM`(제스처 동작) / `SEARCH`(두리번)

## 하드웨어

- Raspberry Pi Pico (MicroPython)
- SG90 180° 서보 2개
  - **GP14 = Pan (좌우)**, **GP15 = Tilt (위아래)**
  - 서보 전원은 외부 5V 권장 (GND는 Pico와 공통). USB 전원만 쓰면 빠르게 움직일 때 Pico가 멈추거나 USB가 끊길 수 있음
- USB 웹캠 (이름에 `WEBCAM`이 들어간 카메라를 자동으로 찾음, 짐벌에 장착)

## 설치 (PC, 처음 한 번)

Python 3.11 권장

```bash
python3.11 -m venv ~/gimbal-env
~/gimbal-env/bin/pip install -r pc/requirements.txt
```

## Pico에 펌웨어 올리기 (처음 한 번, 또는 pico/main.py를 바꿨을 때)

Pico에 MicroPython이 설치되어 있어야 함. `cam_test.py`, Thonny 등 Pico 포트를 쓰는 프로그램은 모두 닫고,
먼저 Pico 포트를 확인 (`2e8a`가 들어간 줄. 웹캠도 시리얼 포트를 하나 만들기 때문에 자동 선택은 피함):

```bash
~/gimbal-env/bin/mpremote devs
```

```bash
~/gimbal-env/bin/mpremote connect /dev/cu.usbmodemXXXX cp pico/main.py :main.py + reset
```

리셋되면 서보가 90°(정면)로 이동함

## 실행

```bash
cd pc
~/gimbal-env/bin/python cam_test.py
```

- 라이브 뷰: http://localhost:5001  (같은 Wi‑Fi의 다른 기기에서는 터미널에 나오는 `http://<IP>:5001`)
- 상태(JSON): http://localhost:5001/status
- 종료: `Ctrl+C`
- 웹캠 없이 내장 카메라로 인식만 시험: `PREFER_CAM=FaceTime ~/gimbal-env/bin/python cam_test.py`
  (내장 카메라는 짐벌에 달려 있지 않아 Pan/Tilt 값이 한계까지 가는 게 정상)

## 파일 구조

```
pc/
  cam_test.py       메인 프로그램: 얼굴/손 인식, 모드 전환(추적·동작·두리번), Pico 전송, 웹 라이브 뷰
  behaviors.py      손 제스처 판별 규칙 + 동작(원 돌리기, 끄덕임, 두리번) 모양 — 크기·속도는 맨 위 상수로 조절
  camera_worker.py  웹캠 전담 자식 프로세스 (USB가 끊겼다 붙어도 다시 열 수 있게 프로세스째 재시작)
  yunet.onnx        얼굴 인식 모델 (OpenCV Zoo YuNet, MIT License)
  requirements.txt
pico/
  main.py           Pico 펌웨어: "P<pan>,T<tilt>" 명령을 받아 20ms마다 스프링 계산으로 서보를 부드럽게 이동
```

```
[웹캠] → camera_worker.py → cam_test.py ─┬─ 얼굴/손 인식 → 모드 결정 → "P90.4,T85.2" → [Pico] → 서보
                                          └─ Flask 웹 서버 → 브라우저 라이브 뷰
```

## 자주 조절하는 값

| 파일 | 값 | 의미 |
|---|---|---|
| `pc/cam_test.py` | `PAN_DIR`, `TILT_DIR` | 짐벌이 얼굴 반대쪽으로 가면 부호(1 / -1)를 바꿈. 골격을 다시 조립하면 확인 |
| `pc/cam_test.py` | `TRACK_K` | 따라붙는 세기 (0.8). 목표를 지나치면 0.6으로 |
| `pc/cam_test.py` | `SEARCH_AFTER` | 얼굴을 놓친 뒤 두리번 시작까지 (2초) |
| `pc/behaviors.py` | `CIRCLE_*`, `NOD_*`, `SEARCH_*` | 동작 크기·속도 |
| `pico/main.py` | `STIFF`, `V_MAX`, `A_MAX` | 서보 움직임의 빠르기·부드러움. **바꾸면 `pc/cam_test.py`의 `SPRING_*`도 같게** |

## 문제 해결

- **짐벌이 안 움직임**: 프로그램 종료 → Pico USB 뽑았다 다시 꽂기 → 다시 실행 (서보 전류 때문에 Pico가 멈추는 경우)
- **화면이 자주 멈춤 / "카메라 끊김"**: 웹캠 USB 접촉 불량. 짐벌이 움직일 때 케이블이 흔들리지 않게 고정, 허브 대신 PC에 직접 연결
- **좌우가 뚝뚝 끊김**: 기계적 마찰(회전판이 바닥에 닿음, 축 어긋남, 무게 쏠림) 또는 서보 기어 손상
- **macOS 카메라 권한**: 처음 실행 시 터미널 앱의 카메라 접근을 허용해야 함
