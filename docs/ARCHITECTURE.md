# 구조

## 한눈에

```
[웹캠] ─USB─▶ camera_worker.py (자식 프로세스) ─raw 프레임(stdout)─▶ devices.CamReader
                                                                        │
  app.py ─┬─ vision_loop  (vision.py)  : 얼굴·손 인식, 제스처 판별, HUD ─┤
          │                                       │ State (state.py)    │
          ├─ control_loop (control.py) : 모드 결정, 목표 각도 계산 ◀─────┘
          │        │ "P90.4,T85.2\n" (USB 시리얼, 115200)
          │        ▼
          │   devices.PicoLink ─USB─▶ [Pico] pico/main.py : 20ms마다 스프링 → 서보 PWM (GP14, GP15)
          └─ Flask : / (페이지), /video (MJPEG), /status (JSON), /snap (스냅샷 저장)
```

- 프로세스 2개 (app.py, camera_worker.py) + Pico
- app.py 안의 스레드: vision_loop, control_loop, Flask 요청 처리, CamReader 읽기
- 스레드끼리는 `State` 객체 하나로 값을 주고받음 (vision이 쓰고 control이 읽음)

## 파일별 책임

| 파일 | 책임 | 바꿀 일이 있는 경우 |
|---|---|---|
| `config.py` | 모든 조절 값 | 방향·속도·동작 크기·포트 |
| `behaviors.py` | 손 모양 → 제스처 판별, 동작 모양(시간 → 각도 오프셋) | 새 제스처·새 동작 추가 |
| `control.py` | 모드 전환, 지연 보정 추적, Pico 전송 | 모드 규칙 변경 |
| `vision.py` | 얼굴(YuNet)·손(MediaPipe) 인식, 화면 표시 | 인식 대상 추가, HUD |
| `devices.py` | 카메라 프로세스·Pico 시리얼 연결, 자동 재연결 | 하드웨어 연결 방식 |
| `camera_worker.py` | 카메라 하나를 열어 프레임 송출 | 카메라 선택 규칙 |
| `pico/main.py` | 명령 수신, 스프링 계산, 서보 PWM | 서보 핀·펄스 폭 |

## 시리얼 프로토콜 (PC → Pico)

- 형식: `P<pan>,T<tilt>\n` (ASCII, 각도 단위 °, 소수 1자리). 예: `P90.0,T90.0`
- 각도 범위: Pan 20~160, Tilt 30~150 (Pico가 다시 한 번 제한)
- 목표가 바뀔 때만 보냄 (최대 50회/초). Pico는 응답하지 않음
- Pico는 목표가 드문드문 와도 20ms마다 임계 감쇠 스프링으로 현재 각도를 목표 쪽으로 옮겨 매끄럽게 움직임
  - `acc = STIFF²·(목표 − 현재) − 2·STIFF·속도`, 가속도 ≤ A_MAX, 속도 ≤ V_MAX
- 시험: 시리얼 터미널(예: `python -m serial.tools.miniterm <port> 115200`)에서 `P60,T90` 입력 후 Enter

## 모드 전환 (control.py)

```
          제스처(흔들기/브이)                       동작 끝 (시작 위치로 복귀)
 TRACK ─────────────────────────▶ ANIM ─────────────────────────────▶ TRACK
   │  ▲                                ▲
   │  │ 얼굴이 다시 잡힘                 │ 제스처
   ▼  │                                │
 SEARCH ───────────────────────────────┘
 (얼굴을 SEARCH_AFTER초 못 봄 + 손도 안 보임)
```

- ANIM 중에는 추적·제스처를 무시. 끝난 뒤 `GESTURE_COOLDOWN`초 동안 새 제스처 무시
- 브이는 계속 들고 있어도 한 번만 동작 (손을 내렸다 다시 해야 함)
- 카메라가 끊긴 동안(`st.cam_name == ""`)에는 아무 동작도 하지 않음

## 지연 보정 추적

- 문제: 카메라 촬영 → 인식 → 명령 전달까지 0.15~0.35초 지연. 단순히 "오차만큼 더 돌리기"를 빠르게 하면 이미 반영된 오차를 또 반영해 목표를 지나치고 흔들림
- 해결: PC가 Pico와 같은 스프링 계산(`SpringModel`)을 돌려 짐벌 각도를 추정·기록하고, 목표 = **그 프레임이 찍힌 순간의 각도** + 오차 × `TRACK_K`
- 그래서 `pc/config.py`의 `SPRING_*`, `PAN_MIN…TILT_MAX`는 `pico/main.py`와 반드시 같아야 함 (`check_setup.py`가 검사)

## 새 제스처·동작 추가하기

1. `behaviors.py`의 `hand_shape()`에 손 모양 규칙 추가 (손가락 펴짐 `ext[0..3]` = 검지·중지·약지·소지)
2. `GestureDetector.update()`에서 그 모양이 완성되면 이름을 반환
3. `GESTURE_ANIM`에 `제스처 → 동작` 연결, `ANIM_SEC`에 길이, `anim_offset()`에 시간 → (pan, tilt) 오프셋
   - 오프셋은 0에서 시작해 0으로 끝나야 매끄러움 (`_ramp` 참고)
   - 한 번 왕복이 0.3초보다 짧으면 Pico 스프링이 크기를 많이 줄임
4. 크기·속도 상수는 `config.py`에
