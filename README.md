# sensor-data-replayer

자율주행 차량의 멀티 센서 데이터(LiDAR, GNSS, Camera)를 수집·처리하는 분산 파이프라인 시스템.

## 개요

차량에 장착된 센서로부터 데이터를 수신하고, UI 클라이언트의 요청에 따라 센서 데이터를 다운로드·재생(UDP 송출)하는 파이프라인입니다. 4개의 독립 프로세스(`REST Server`, `Message Bridge`, `Downloader`, `Streamer`)가 Redis pub/sub을 통해 통신합니다.

## 아키텍처

```mermaid
flowchart TB
    UI([UI Client<br/>Socket.IO])
    REST["REST Server<br/>FastAPI + Socket.IO :9999"]
    MB[Message Bridge]

    subgraph DL[Downloader]
        direction TB
        DMGR[Downloader Manager]
        DLIDAR[LiDAR Module × 8]
        DGNSS[GNSS Module × 1]
        DCAM[Camera Module × 10]
        DMGR <-->|Inner Queue| DLIDAR
        DMGR <-->|Inner Queue| DGNSS
        DMGR <-->|Inner Queue| DCAM
    end

    subgraph ST[Streamer]
        direction TB
        SMGR[Streamer Manager]
        SLIDAR[LiDAR Module × 8]
        SGNSS[GNSS Module × 1]
        SCAM[Camera Module × 10]
        SMGR <-->|Inner Queue| SLIDAR
        SMGR <-->|Inner Queue| SGNSS
        SMGR <-->|Inner Queue| SCAM
    end

    SINK([Sensor Sink<br/>UDP])

    UI <-->|Socket.IO message| REST
    REST <-->|Redis pub/sub| MB
    MB <-->|Redis pub/sub| DMGR
    MB <-->|Redis pub/sub| SMGR
    ST -->|UDP sendto| SINK
```

- **Downloader**: storage(LocalStorage / 추후 S3)에서 pcap 등 원본 데이터를 받아 로컬 캐시에 저장
- **Streamer**: 로컬 캐시의 pcap을 읽어 센서별 IP/PORT로 UDP 송출 (Play/Pause/Seek/Stop/Close 상태 머신)

## 지원 센서

| 타입 | 모델 | 수량 |
|------|------|------|
| LiDAR (루프) | AT128 (Front / Right / Rear / Left) | 4 |
| LiDAR (범퍼) | RSBP (Front / Right / Rear / Left) | 4 |
| GNSS | GNSS | 1 |
| Camera | AM20 (10 방향) | 10 |

## 기술 스택

| 분류 | 기술 |
|------|------|
| 언어 | Python 3.14 |
| 패키지 관리 | uv |
| REST / WebSocket | FastAPI + python-socketio + uvicorn |
| IPC 브로커 | Redis 7 (pub/sub) |
| 직렬화 | json (dataclass asdict) |
| 린팅 / 포맷 | ruff |
| 타입 체크 | pyright |
| 테스트 | pytest |
| 공통 라이브러리 | python-library (내부) |
| 스토리지 추상화 | python-library `IStorage` (LocalStorage / 추후 S3) |

## 디렉터리 구조

```
sensor-data-replayer/
├── conf/
│   ├── application.conf           # 서비스 설정 (Redis, REST, Storage 등)
│   ├── application.test.conf      # e2e 테스트용 설정 (로컬 원본·캐시, 송출 127.0.0.1)
│   └── logging.conf               # 로깅 설정
├── scripts/
│   ├── dev.sh                     # e2e 테스트(tests/test_client)를 테스트용 설정으로 실행
│   └── seed_storage.py            # 통합 테스트용 더미 데이터 generator
├── src/
│   ├── app/
│   │   ├── downloader/            # 다운로더 프로세스 (manager + sensor modules)
│   │   ├── streamer/              # 스트리머 프로세스 (manager + sensor modules, state machine)
│   │   ├── message_bridge/        # 메시지 브릿지 프로세스
│   │   ├── rest/                  # REST / WebSocket 프로세스
│   │   └── app_object.py          # 멀티프로세스 app 베이스
│   ├── common/
│   │   ├── event_bus/             # Redis / 내부 큐 이벤트 버스
│   │   └── process/               # 프로세스 베이스 클래스
│   ├── config/                    # 설정 로더
│   ├── define/                    # 통신 타입 Enum
│   ├── pcaps/                     # PCAP reader/pool/packet (Streamer가 사용)
│   ├── process_category/          # 프로세스 카테고리 레지스트리
│   ├── sensor_category/           # 센서 enum + sensor_id ↔ category 매핑
│   ├── protocol/                  # 메시지 프로토콜 정의 (playable_list/play/pause/seek/close/stop)
│   ├── utils/                     # 공통 유틸리티
│   ├── rest_server_app.py         # REST 서버 진입점
│   ├── message_bridge_app.py      # 메시지 브릿지 진입점
│   ├── downloader_app.py          # 다운로더 진입점
│   └── streamer_app.py            # 스트리머 진입점
└── tests/
    ├── test_client/               # socket.io 클라이언트 e2e 테스트 (시나리오별 분할, 테스트마다 앱 4개를 띄움)
    └── test_process_category/
```

## 사전 요구사항

- Python 3.14+
- [uv](https://docs.astral.sh/uv/) 설치
- Redis 서버 실행 중 (기본: `localhost:6379`)

## 설치

```bash
# 저장소 클론
git clone git@github.com:Sinminbeom/sensor-data-replayer.git
cd sensor-data-replayer

# 의존성 설치
uv sync --dev
```

## 설정

`conf/application.conf`를 환경에 맞게 수정합니다. 모든 키는 `UPPER_SNAKE_CASE`.
다른 설정 파일로 띄우려면 환경 변수 `REPLAYER_CONFIG_PATH`에 경로를 준다(앱이 띄우는 하위 프로세스도 같은 파일을 읽는다).
`ROOT`가 상대 경로면 앱을 띄운 위치(저장소 루트) 기준으로 푼다.

```ini
[COMMON]
PROJECT_NAME = sensor-data-replayer
CHANNEL_NAME = test           ; Redis pub/sub 채널명

[STORAGE]
TYPE = S3                     ; 원본 저장소: S3 또는 LOCAL (없으면 S3)
ROOT = /oncx-dev-common-assets-bucket   ; S3는 /<bucket>, LOCAL은 로컬 디렉터리
PREFIX = test/split

[STORAGE_CACHE]
ROOT = /home/.../sensor-data-replayer/data   ; Downloader가 받은 데이터를 저장하는 로컬 캐시
PREFIX = cache                ; Streamer는 후속 phase에서 이 경로를 읽음

[IMDG]
SERVER_IP = 127.0.0.1         ; Redis 호스트
SERVER_PORT = 6379            ; Redis 포트
POOL_SIZE = 10
SCHEMA_NAME = COM

[REST]
BIND_IP = 0.0.0.0
BIND_PORT = 9999              ; WebSocket 서버 포트

[STREAM]
STREAM_NAME = downloader_tasks
GROUP_NAME = downloader_group

[STREAM_OUTPUT]
; 센서별 UDP 송출 대상 (키 형식: <SENSOR_NAME>_IP / <SENSOR_NAME>_PORT)
AT128_ROOF_FRONT_IP   = 192.168.20.100
AT128_ROOF_FRONT_PORT = 2368
GNSS_IP   = 192.168.20.100
GNSS_PORT = 5000
; ... (다른 센서)

[PLAYER]
BUFFER_SIZE = 1000            ; PCAP 재생 버퍼 크기
READER_BUFFERING_TIME = 2     ; reader가 미리 채워두는 시간(초)
FILE_REFIND_COUNT = 3
FILE_REFIND_SLEEP_TIME = 0.1
```

### 스토리지 레이아웃

```
{ROOT}/{PREFIX}/{vehicle_id}/{category}/{sensor_id}/{yyyyMMdd}/{HH}/{MM}/<이름>_{ts}.pcap
```

- `category`: `lidar` / `gnss` / `camera` (sensor_id로부터 자동 결정)
- `sensor_id`는 요청의 대소문자 그대로 쓴다(예: `AT128_ROOF_FRONT`)
- 파일명 끝 14자리(`YYYYMMDDHHMMSS`)에서 timestamp 추출. 캐시에는 `{sensor_id}_{ts}.pcap`으로 저장한다
- 분 단위 디렉터리 파티션 (S3 prefix 효율 + 파일 수 분산)

## 실행

4개 프로세스를 각각 별도 터미널에서 실행합니다.

```bash
# 1. REST 서버
uv run python src/rest_server_app.py

# 2. 메시지 브릿지
uv run python src/message_bridge_app.py

# 3. 다운로더
uv run python src/downloader_app.py

# 4. 스트리머
uv run python src/streamer_app.py
```

e2e 테스트는 앱을 직접 띄우므로 위 프로세스를 따로 띄우지 않는다(아래 "통합 테스트").

## 통합 테스트

`tests/test_client`는 UI 대신 Socket.IO로 요청을 보내고 응답과 UDP 송출까지 확인하는 e2e 테스트다. AWS 자격 증명 없이 로컬에서 돈다.

```bash
# 1. Redis 띄우기 (설정의 IMDG 주소, 기본 127.0.0.1:6379)
docker run -d --rm --name replayer-redis -p 127.0.0.1:6379:6379 redis:7.2

# 2. e2e 실행 (REPLAYER_CONFIG_PATH=conf/application.test.conf로 pytest를 돌린다)
./scripts/dev.sh
./scripts/dev.sh -k test_play_then_seek   # 인자는 pytest에 그대로 넘긴다

# 3. 정리
docker stop replayer-redis
```

- 테스트용 설정(`conf/application.test.conf`)은 원본을 로컬 `data/e2e/source`에서, 캐시를 `data/e2e/cache`에 두고, 모든 센서를 `127.0.0.1`로 송출한다.
- conftest가 원본 경로에 가짜 PCAP(센서 2개, 4초, 1초 파일마다 0.1초 간격 패킷 10개)을 만들고 끝나면 지운다.
- 테스트마다 앱 4개를 새로 띄우고 끝나면 프로세스 그룹째 내린다. 앱 출력은 `data/e2e/logs/<테스트>/`에 남는다.
- 채널·스트림·그룹 이름이 기본 설정과 달라 같은 Redis에 개발용 앱이 떠 있어도 메시지가 섞이지 않는다. 다만 REST 포트(9999)는 같으므로, 이미 떠 있는 서버가 있으면 테스트가 바로 실패한다.
- 원본이 LOCAL이 아닌 설정(기본 `application.conf`)으로 `uv run pytest`를 돌리면 e2e는 skip한다.

## 개발

```bash
# 린팅 / 포맷
uv run ruff check . --fix
uv run ruff format .

# 타입 체크
uv run pyright

# 테스트
uv run pytest
```

## 메시지 프로토콜

UI 클라이언트는 Socket.IO `message` 이벤트로 JSON 메시지를 전송하고 동일 채널로 응답을 수신합니다.

### 요청 (PD_PLAYABLE_LIST_REQ)

```json
{
  "protocol_id": "PD_100",
  "message_direction": 0,
  "sender": "UI",
  "receiver": "REST_SERVER",
  "vehicle_id": "vehicle-001",
  "sensor_id_list": ["AT128_ROOF_FRONT", "GNSS"],
  "start_time": "20240101120000",
  "end_time": "20240101120100"
}
```

### 응답 (PD_PLAYABLE_LIST_REP)

```json
{
  "protocol_id": "PD_101",
  "message_direction": 1,
  "sender": "MESSAGE_BRIDGE/MESSAGE_BRIDGE",
  "receiver": "REST_SERVER/REST_SERVER",
  "code": "OK",
  "code_nm": "OK",
  "reason": "",
  "sensor_id_list": ["AT128_ROOF_FRONT", "GNSS"],
  "section_list": [
    { "sectionId": 0, "startTime": "20240101120000", "endTime": "20240101120100" }
  ]
}
```

| protocol_id | 방향 | 설명 |
|---|---|---|
| `PD_100` (PD_PLAYABLE_LIST_REQ) | UI → REST | 재생 가능한 센서 데이터 목록 요청 |
| `PD_101` (PD_PLAYABLE_LIST_REP) | REST → UI | 모든 요청 센서가 동시에 보유한 시간 구간 (1초 단위 교집합) |
| `PD_200` / `PD_201` (PLAY)       | UI ↔ REST | 재생 시작 — Streamer가 UDP 송출 개시 |
| `PD_203` (PLAY_ERROR_NOTI) | REST → UI | 재생 도중 난 에러 알림 — `sensor_id`와 `reason`을 담는다 |
| `PD_400` / `PD_401` (PAUSE)      | UI ↔ REST | 일시정지 |
| `PD_500` / `PD_501` (SEEK)       | UI ↔ REST | 특정 timestamp로 이동 |
| `PD_300` / `PD_301` (CLOSE)      | UI ↔ REST | 세션 종료 |
| `PD_600` / `PD_601` (STOP)       | UI ↔ REST | 재생 중지 |

REST Server는 클라이언트에게서 요청(`PD_100`·`PD_200`·`PD_300`·`PD_400`·`PD_500`·`PD_600`)만 받는다. 그 밖의 `protocol_id`는 응답 없이 무시한다.

Streamer는 재생이 끝나거나 중지·종료될 때까지 재생 상태를 유지한다.

- 일시정지는 재생 중에만, seek는 재생 중과 일시정지 중에 받는다. 일시정지 중에 seek하면 그 위치부터 다시 송출한다.
- seek 시각은 재생 요청의 `start_time` 이상 `end_time` 미만이어야 한다. 벗어나거나 형식(`YYYYMMDDHHMMSS`)이 틀리면 `INVALID_REQUEST`와 사유로 거절하고, 하던 재생이나 일시정지를 그대로 유지한다.
- 송출이 오류로 멈춘 센서는 seek로 되살리거나 빼고 재생하지 않는다. 멈춘 센서가 있을 때 보낸 seek는 `INVALID_REQUEST`로 응답하고, 모든 센서를 멈춘 뒤 `PD_203`을 보낸다.
- 새 재생 요청은 재생 중과 일시정지 중에는 `INVALID_REQUEST`로 거절한다. 모든 센서가 끝까지 송출했거나 STOP/CLOSE를 보낸 뒤에 받는다.
- `PD_100`은 목록을 받은 뒤 재생하지 않았어도 다시 보낼 수 있고, 새 목록이 앞의 목록을 대신한다. 다시 보낸 요청이 조회 중 실패하면 앞의 목록도 버려지므로 `PD_100`부터 다시 보낸다. 목록을 찾거나 내려받는 중에는 `INVALID_REQUEST`로 거절한다.
- 재생 요청의 구간은 마지막으로 받은 `section_list`의 한 구간 안에 있어야 하고, 센서는 그 목록을 요청할 때 넣은 것이어야 한다. 구간이나 센서의 일부만 재생할 수 있다. 벗어나면 `INVALID_REQUEST`와 사유로 거절하며, 목록을 다시 요청하지 않고 올바른 구간을 보내면 된다.
- `PD_201` OK 뒤에 PCAP 읽기나 송출이 실패하면 모든 센서의 송출을 멈추고 `PD_203`을 한 번 보낸다. 읽기 실패는 그 전까지 읽어 둔 패킷을 보낸 뒤에 알린다. 그 뒤에는 새 재생 요청을 받는다. 재생이 시작되기 전의 에러는 `PD_201`로 응답하고, 정상 종료는 알리지 않는다.
- STOP/CLOSE는 언제든 받는다. 재생 응답 전에 보내면 내려받기와 재생을 취소하고 `PD_201`을 `INVALID_REQUEST`로 응답한다.
- CLOSE는 받아 둔 재생 가능 목록도 지우므로 `PD_100`부터 다시 보낸다. STOP은 내려받는 중일 때만 지운다.

`section_list`의 각 element는 `[startTime, endTime]` 1초 단위 연속 구간 — 모든 요청 센서가 그 구간에 데이터를 가지고 있음을 보장.

내부적으로 각 `PD_*` 외부 프로토콜은 IMDG(Redis pub/sub) 단계의 `숫자` 프로토콜과 sensor module 단계의 `-숫자` (INR_) 프로토콜로 fan-out 됩니다. 정의는 [src/protocol/protocol_meta.py](src/protocol/protocol_meta.py)의 `E_PROTOCOL_ID`를 참조하세요.

## 흐름 요약

```mermaid
sequenceDiagram
    autonumber
    participant UI as UI Client
    participant REST as REST Server
    participant MB as Message Bridge
    participant MGR as Downloader Manager
    participant MOD as Sensor Module × N

    UI->>REST: PD_PLAYABLE_LIST_REQ
    REST->>MB: PLAYABLE_LIST_REQ (IMDG)
    MB->>MGR: PLAYABLE_LIST_REQ (IMDG)
    Note over MGR: state: WAIT → PLAYABLE
    MGR->>MOD: INR_PLAYABLE_LIST_REQ × N (Inner Queue)
    Note over MOD: LookupThread:<br/>storage 조회 + section 계산
    MOD-->>MGR: INR_PLAYABLE_LIST_REP × N
    Note over MGR: N-way 교집합 계산
    MGR-->>MB: PLAYABLE_LIST_REP (IMDG)
    Note over MGR: state: PLAYABLE → DOWNLOAD_READY
    MB-->>REST: PD_PLAYABLE_LIST_REP (IMDG)
    REST-->>UI: emit("message")
```

