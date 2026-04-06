# Facebook Messenger 데이터 추출 툴킷

Facebook Messenger 대화 데이터를 추출, 처리 및 Neo4j 그래프 데이터베이스와 동기화하는 Python 도구 모음입니다.

## 특징

- **다양한 데이터 소스 지원**: Facebook DYI 백업, E2E 암호화된 백업, Chrome CDP를 통한 실시간 스크래핑
- **데이터 정규화**: 서로 다른 형식의 데이터를 통합된 메시지 모델로 변환
- **증분 업데이트**: 새 메시지만 효율적으로 병합
- **Neo4j 동기화**: 대화 데이터를 지식 그래프로 저장 (선택 사항)
- **구조화된 로깅**: 디버깅 및 모니터링을 위한 상세한 로그
- **타입 안전성**: 전체 코드베이스의 타입 힌트와 Pydantic 모델

## 설치

### 필수 의존성

Python 3.12 이상이 필요합니다.

```bash
# 기본 설치
pip install fb-messenger

# 개발 의존성 포함
pip install "fb-messenger[dev]"

# Neo4j 동기화를 위한 선택적 의존성
pip install "fb-messenger[neo4j]"
```

### Chrome 원격 디버깅 설정 (CDP 추출용)

Chrome에서 Facebook Messenger를 열기 전에 원격 디버깅 포트를 활성화하세요:

**macOS/Linux:**
```bash
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=18800
```

**Windows:**
```cmd
"C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=18800
```

## 사용법

### CLI 명령어

설치 후 `fb-messenger` 명령어를 사용할 수 있습니다.

#### 정보 보기

```bash
fb-messenger info
```

현재 구성과 환경 상태를 표시합니다.

#### 메시지 추출

```bash
# 증분 모드 (기본값)
fb-messenger extract --mode incremental

# 전체 추출
fb-messenger extract --mode full

# 최근 메시지만 (E2E 암호화 이후)
fb-messenger extract --mode recent

# 특정 타임스탬프 이후의 메시지
fb-messenger extract --since 1727502081898
```

#### 백업 파싱

Facebook DYI 백업 ZIP 파일을 파싱합니다.

```bash
# 특정 ZIP 파일 파싱
fb-messenger parse --zip-path /path/to/backup.zip

# 백업 디렉토리의 모든 ZIP 파싱
fb-messenger parse
```

#### 데이터 병합

백업 데이터와 스크래핑된 데이터를 병합합니다.

```bash
# 기본 병합
fb-messenger merge

# 사용자 정의 경로 지정
fb-messenger merge --backup-path /path/to/backup.json --recent-path /path/to/recent.json
```

#### Neo4j 동기화

```bash
# 전체 동기화
fb-messenger sync

# 증분 동기화
fb-messenger sync --incremental

# 특정 타임스탬프 이후의 메시지만 동기화
fb-messenger sync --since 1727502081898
```

#### 전체 업데이트 파이프라인

추출 → 병합 → 동기화를 한 번에 실행합니다.

```bash
fb-messenger update --mode incremental

# Neo4j 동기화 건너뛰기
fb-messenger update --mode incremental --skip-sync
```

#### 상태 확인

```bash
fb-messenger status
```

프로젝트 상태(메시지 수, 마지막 동기화 등)를 표시합니다.

### 운영 스크립트 (로그인/탭 이슈 대응)

운영/cron 환경에서는 아래 스크립트를 사용하면 CDP 상태, messenger 탭 존재, hard-fail 정책을 함께 처리합니다.

```bash
# CDP 포트(기본 18800) + messenger 탭 점검
scripts/messenger_ops.sh check

# CDP 미기동 시 Chrome 디버그 모드 기동 + messenger 탭 자동 오픈/재시도
scripts/messenger_ops.sh ensure-tab

# 안전 동기화: ensure-tab -> extract(0건 hard fail) -> merge -> sync
scripts/messenger_ops.sh sync-safe
```

`scripts/periodic_sync.sh`는 내부적으로 `scripts/messenger_ops.sh sync-safe`를 호출합니다.

### Python API

#### 설정

```python
from fb_messenger.settings import get_settings

# 기본 설정 사용
settings = get_settings()

# 환경 변수로 설정 가능
# CHROME_DEBUG_PORT=18800
# MESSENGER_USER_ID=1837396014
# NEO4J_URI=bolt://localhost:7687
```

#### 백업 파싱

```python
from fb_messenger.extractors.backup_parser import BackupParser
from fb_messenger.settings import get_settings

settings = get_settings()
parser = BackupParser(settings)
result = parser.parse()

print(f"총 {result.message_count}개의 메시지를 파싱했습니다.")
for message in result.data.messages:
    print(f"{message.sender}: {message.text[:50]}...")
```

#### CDP 추출

```python
import asyncio
from fb_messenger.extractors.cdp_extractor import CDPExtractor
from fb_messenger.extractors.base import ExtractionMode
from fb_messenger.settings import get_settings

async def extract_messages():
    settings = get_settings()
    extractor = CDPExtractor(settings)
    result = await extractor.extract(mode=ExtractionMode.INCREMENTAL)
    return result

# asyncio.run(extract_messages())
```

#### 메시지 병합

```python
from fb_messenger.processing.merger import MessageMerger
from fb_messenger.settings import get_settings

settings = get_settings()
merger = MessageMerger(settings)

# 전체 병합
thread_data = merger.merge()

# 증분 병합
master_data, last_ts = merger.load_master()
if master_data:
    updated = merger.incremental_merge(master_data, new_messages)
    merger.save_master(updated)
```

#### Neo4j 동기화

```python
import asyncio
from fb_messenger.sync.neo4j_sync import MessengerSync
from fb_messenger.settings import get_settings

async def sync_to_neo4j():
    settings = get_settings()
    syncer = MessengerSync(settings)
    stats = await syncer.sync(incremental=True, since_ts=1727502081898)
    return stats

# stats = asyncio.run(sync_to_neo4j())
# print(f"동기화 완료: {stats}")
```

## 데이터 모델

### Message

단일 메시지를 나타내는 통합 모델입니다.

```python
from fb_messenger.models.message import Message

message = Message(
    text="안녕하세요!",
    sender="마눌",
    sender_name="박보미",
    timestamp_ms=1727502081898,
    datetime="2024-09-28T14:41:21",
    source="dyi",
    photos=[MediaItem(uri="photo_123.jpg")],
)
```

### ThreadData

대화 스레드의 전체 데이터를 나타냅니다.

```python
from fb_messenger.models.thread import ThreadData, DateRange

thread_data = ThreadData(
    source="facebook_backup_merged",
    thread_id="100001639370838",
    thread_name="마눌 (박보미)",
    participants=["효섭 (Hyo-Seop Kim)", "마눌 (박보미)"],
    date_range=DateRange(from_date="2016-01-15", to_date="2026-02-09"),
    total_messages=1000,
    messages=[...],
)
```

### MediaItem

미디어 첨부 파일을 나타냅니다.

```python
from fb_messenger.models.media import MediaItem

photo = MediaItem(
    uri="messages/inbox/thread/photos/123.jpg",
    creation_timestamp=1727502081,
)
```

## 환경 변수

`.env` 파일 또는 환경 변수로 설정할 수 있습니다.

```bash
# Chrome DevTools Protocol
CHROME_DEBUG_PORT=18800

# Messenger 설정
MESSENGER_USER_ID=1837396014
MESSENGER_BOMI_USER_ID=100001639370838
MESSENGER_LS_GRAPHQL_DOC_ID=8996647210435532
MESSENGER_GRAPHQL_ENDPOINT=https://www.messenger.com/api/graphql/

# 백업 설정
BACKUP_DIR=./messenger_backup
BACKUP_BOMI_THREAD=e2ee_cutover/bagbominim_10205198166633889
BACKUP_E2E_ZIP_NAME=messages.zip
BACKUP_LAST_TIMESTAMP_MS=1727502081898

# Neo4j (선택 사항)
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password

# 로깅
LOG_LEVEL=INFO
LOG_FORMAT=console

# 출력 디렉토리
OUTPUT_DIR=./output
```

## 프로젝트 구조

```
src/fb_messenger/
├── __init__.py           # 패키지 초기화
├── __main__.py           # CLI 엔트리 포인트
├── settings.py           # Pydantic 설정 모델
├── logging_config.py     # 구조화된 로깅
├── validators.py         # 입력 유효성 검사
├── cdp/                  # Chrome DevTools Protocol
│   ├── client.py         # CDP 클라이언트
│   ├── evaluator.py      # JavaScript 실행기
│   └── exceptions.py     # CDP 예외
├── extractors/           # 데이터 추출
│   ├── base.py           # 기본 추출기 인터페이스
│   ├── backup_parser.py  # Facebook 백업 파서
│   └── cdp_extractor.py  # CDP 기반 메시지 추출기
├── models/               # 데이터 모델
│   ├── message.py        # 메시지 모델
│   ├── thread.py         # 스레드 모델
│   └── media.py          # 미디어 모델
├── processing/           # 데이터 처리
│   ├── normalizer.py     # 메시지 정규화
│   ├── sender.py         # 발신자 이름 정규화
│   └── merger.py         # 메시지 병합 로직
└── sync/                 # Neo4j 동기화
    ├── graph_store.py    # 그래프 저장소 인터페이스
    └── neo4j_sync.py     # Neo4j 동기화 구현
```

## 개발

### 테스트 실행

```bash
# 전체 테스트
pytest

# 커버리지 포함
pytest --cov=fb_messenger --cov-report=html

# 느린 테스트 제외
pytest -m "not slow"
```

### 코드 형식화

```bash
# Ruff 린터
ruff check src/

# Ruff 포맷터
ruff format src/

# mypy 타입 확인
mypy src/
```

## 라이선스

MIT License

## 기여

기여를 환영합니다! Pull Request를 제출해 주세요.

## 참고

- Facebook GraphQL doc_id: `8996647210435532` (LSPlatformGraphQLLightspeedRequestQuery)
- Chrome DevTools Protocol 문서: https://chromedevtools.github.io/devtools-protocol/
- Pydantic 문서: https://docs.pydantic.dev/
