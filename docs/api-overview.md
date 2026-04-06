# API 개요

이 문서는 fb-messenger 패키지의 전체 API 구조와 사용법을 설명합니다.

## 패키지 구조

```
fb_messenger/
├── models/           # 데이터 모델 (Pydantic)
│   ├── message.py    # 메시지 모델
│   ├── thread.py     # 스레드 모델
│   └── media.py      # 미디어 모델
├── extractors/       # 데이터 추출
│   ├── base.py       # 기본 추출기 인터페이스
│   ├── backup_parser.py  # 백업 파서
│   └── cdp_extractor.py  # CDP 추출기
├── processing/       # 데이터 처리
│   ├── normalizer.py # 정규화
│   ├── sender.py     # 발신자 감지
│   └── merger.py     # 병합
├── cdp/              # Chrome DevTools Protocol
│   ├── client.py     # CDP 클라이언트
│   ├── evaluator.py  # JavaScript 실행기
│   └── exceptions.py # 예외
├── sync/             # Neo4j 동기화
│   ├── graph_store.py    # 그래프 저장소 인터페이스
│   └── neo4j_sync.py     # Neo4j 동기화
├── settings.py       # 설정
├── logging_config.py # 로깅
└── validators.py     # 유효성 검사
```

## 모듈별 API 문서

### models/message.py

메시지 데이터를 위한 통합 Pydantic 모델입니다.

```python
from fb_messenger.models.message import Message

# 메시지 생성
message = Message(
    text="안녕하세요!",
    sender="마눌",
    sender_name="박보미",
    timestamp_ms=1727502081898,
    datetime="2024-09-28T14:41:21",
    source="dyi",
)
```

**필드:**
- `text` (str): 메시지 텍스트 내용
- `sender` (str): 정규화된 발신자 라벨
- `sender_name` (str): 원래 발신자 표시 이름
- `timestamp_ms` (int): 에포크 이후 밀리초 단위 타임스탬프
- `datetime` (str | None): ISO 8601 형식의 타임스탬프 문자열
- `source` (str): 데이터 소스 식별자 ("dyi", "e2e", "dom_scraping")
- `photos` (list[MediaItem] | None): DYI 백업 사진 첨부
- `videos` (list[MediaItem] | None): 비디오 첨부
- `images` (list[MediaItem] | None): DOM 스크래핑 이미지 요소
- `audio_files` (list[MediaItem] | None): DYI 오디오 파일
- `audios` (list[MediaItem] | None): DOM 오디오 요소
- `gifs` (list[MediaItem] | None): GIF 첨부
- `files` (list[FileItem] | None): 파일 첨부
- `sticker` (MediaItem | None): DYI 단일 스티커
- `stickers` (list[MediaItem] | None): DOM 스티커 요소
- `share` (ShareItem | None): 공유 링크
- `reactions` (list[ReactionItem] | None): 메시지 반응
- `links` (list[LinkItem] | None): 하이퍼링크
- `call_duration` (int | None): 통화 시간(초)
- `is_unsent` (bool): 삭제된 메시지 여부
- `msg_type` (str | None): E2E 메시지 유형
- `media` (list[MediaItem] | None): E2E 또는 정규화된 소스의 일반 미디어

### models/thread.py

대화 스레드 데이터를 위한 모델입니다.

```python
from fb_messenger.models.thread import ThreadData, DateRange

# 스레드 데이터 생성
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

**ThreadData 필드:**
- `source` (str): 작업 또는 소스 식별자
- `thread_id` (str): Facebook 스레드/사용자 ID
- `thread_name` (str): 대화 표시 이름
- `participants` (list[str]): 참여자 표시 이름 목록
- `date_range` (DateRange | None): 메시지 시간 범위
- `total_messages` (int): 총 메시지 수
- `sender_counts` (dict[str, int]): 발신자 라벨별 메시지 수
- `source_counts` (dict[str, int]): 데이터 소스별 메시지 수
- `media_counts` (dict[str, int]): 유형별 미디어 항목 수
- `messages` (list[Message]): 시간 순서의 모든 메시지
- `parsed_at` (str | None): 백업 파싱 완료 시간
- `merged_at` (str | None): 병합 완료 시간
- `updated_at` (str | None): 증분 업데이트 완료 시간
- `extracted_at` (str | None): DOM 추출 완료 시간

### models/media.py

미디어 첨부 파일을 위한 모델입니다.

```python
from fb_messenger.models.media import MediaItem, FileItem, ShareItem, ReactionItem, LinkItem

# 미디어 항목
photo = MediaItem(
    uri="messages/inbox/thread/photos/123.jpg",
    src="https://scontent-.../123.jpg",
    width=1920,
    height=1080,
    creation_timestamp=1727502081,
)

# 파일 항목
file = FileItem(
    uri="messages/inbox/thread/files/document.pdf",
    name="문서.pdf",
)

# 공유 항목
share = ShareItem(
    link="https://example.com/article",
    text="흥미로운 기사",
)

# 반응 항목
reaction = ReactionItem(
    reaction="\u2764\ufe0f",
    actor="박보미",
)

# 링크 항목
link = LinkItem(
    url="https://example.com",
    text="클릭하세요",
)
```

### settings.py

Pydantic 기반 설정 관리입니다.

```python
from fb_messenger.settings import get_settings

# 설정 로드
settings = get_settings()

# 설정 액세스
chrome_debug_port = settings.chrome.debug_port
user_id = settings.messenger.user_id
output_dir = settings.output_dir
```

**설정 그룹:**
- `ChromeSettings`: CDP 연결 설정
- `MessengerSettings`: Messenger별 식별자 및 GraphQL 구성
- `BackupSettings`: DYI 및 E2E 백업 구성
- `Neo4jSettings`: Neo4j 연결 설정 (선택 사항)
- `LoggingSettings`: 구조화된 로깅 구성

### extractors/base.py

추출기의 기본 인터페이스와 유형입니다.

```python
from fb_messenger.extractors.base import ExtractionMode, ExtractResult, Extractor

# 추출 모드
mode = ExtractionMode.INCREMENTAL  # FULL, INCREMENTAL, RECENT
```

**ExtractionMode:**
- `FULL`: 필터링 없이 모든 메시지 추출
- `INCREMENTAL`: 마지막 기록된 타임스탬프 이후의 메시지만 추출
- `RECENT`: E2E 암호화 시작일 이후의 메시지만 추출

**ExtractResult:**
- `data` (ThreadData): 추출된 스레드 데이터
- `source` (str): 추출 소스 식별자
- `message_count` (int): 추출된 총 메시지 수
- `metadata` (dict[str, Any]): 추가 추출 메타데이터

### extractors/backup_parser.py

Facebook 백업 ZIP 파일 파서입니다.

```python
from fb_messenger.extractors.backup_parser import BackupParser
from fb_messenger.settings import get_settings

settings = get_settings()
parser = BackupParser(settings)
result = parser.parse()

# 결과 액세스
messages = result.data.messages
dyi_count = result.metadata.get("dyi_count", 0)
e2e_count = result.metadata.get("e2e_count", 0)
```

**메서드:**
- `parse()`: 모든 백업 ZIP을 파싱하고 통합 결과 반환
- `parse_dyi_zips(zip_files)`: DYI 백업 ZIP 파일 파싱
- `parse_e2e_zip(zip_path)`: E2E 암호화된 ZIP 파일 파싱
- `find_message_files(zip_path)`: ZIP 아카이브 내에서 메시지 파일 검색
- `collect_media_paths(zip_path)`: DYI ZIP에서 미디어 파일 경로 수집

### processing/normalizer.py

다양한 소스 형식의 메시지 정규화입니다.

```python
from fb_messenger.processing.normalizer import MessageNormalizer, fix_encoding, parse_dom_timestamp

normalizer = MessageNormalizer()

# DYI 메시지 정규화
dyi_message = normalizer.normalize_dyi_message(raw_dyi_dict)

# E2E 메시지 정규화
e2e_message = normalizer.normalize_e2e_message(raw_e2e_dict)

# DOM 메시지 정규화
dom_message = normalizer.normalize_dom_message(raw_dom_dict, source="dom_scraping")

# 스크래핑된 메시지 정규화
scraped_message = normalizer.normalize_scraped_message(raw_scraped_dict)

# 인코딩 수정
fixed_text = fix_encoding(misencoded_string)

# DOM 타임스탬프 파싱
timestamp_ms = parse_dom_timestamp({"datetime": "2024-09-28T14:41:21"})
```

### processing/merger.py

메시지 병합 및 중복 제거입니다.

```python
from fb_messenger.processing.merger import MessageMerger
from fb_messenger.settings import get_settings

settings = get_settings()
merger = MessageMerger(settings)

# 전체 병합
thread_data = merger.merge(
    backup_path="/path/to/backup.json",
    recent_path="/path/to/recent.json"
)

# 증분 병합
master_data, last_ts = merger.load_master()
if master_data:
    updated = merger.incremental_merge(master_data, new_messages)
    merger.save_master(updated)

# 마스터 파일 저장
merger.save_master(data_dict)

# 백업 생성
backup_path = merger.create_backup(file_path)
```

### cdp/client.py

Chrome DevTools Protocol 클라이언트입니다.

```python
import asyncio
from fb_messenger.cdp.client import MessengerCDPClient

async def extract_with_cdp():
    async with MessengerCDPClient() as client:
        # JavaScript 평가
        result = await client.evaluate("document.title")

        # 페이지 내비게이션
        await client.navigate("https://www.messenger.com/t/THREAD_ID")

        # DTSG 토큰 가져오기
        dtsg = await client.get_dtsg_token()

        # 사용자 정보 가져오기
        user_info = await client.get_user_info()

        # 쿠키 가져오기
        cookies = await client.get_cookies()
```

**메서드:**
- `connect()`: Messenger 탭에 연결 (재시도 포함)
- `close()`: WebSocket 연결 닫기
- `reconnect()`: 내비게이션 후 재연결
- `evaluate(expression, timeout)`: JavaScript 표현식 실행
- `navigate(url)`: 새 URL로 내비게이션
- `get_dtsg_token()`: Facebook DTSG CSRF 토큰 검색
- `get_user_info()`: 현재 사용자 정보 검색
- `get_cookies()`: Facebook 및 Messenger 도메인용 쿠키 검색

### sync/neo4j_sync.py

Neo4j 그래프 데이터베이스 동기화입니다.

```python
import asyncio
from fb_messenger.sync.neo4j_sync import MessengerSync
from fb_messenger.settings import get_settings

async def sync_to_neo4j():
    settings = get_settings()
    syncer = MessengerSync(settings)

    # 전체 동기화
    stats = await syncer.sync(incremental=False, since_ts=None)

    # 증분 동기화
    stats = await syncer.sync(incremental=True, since_ts=1727502081898)

    return stats

# stats = asyncio.run(sync_to_neo4j())
# print(f"동기화 완료: {stats}")
```

**동기화 통계:**
- `users` (int): 생성된 사용자 노드 수
- `threads` (int): 생성된 스레드 노드 수
- `messages` (int): 생성된 메시지 노드 수
- `edges` (int): 생성된 관계형 수

**온톨로지:**
- 노드 유형: MessengerThread, MessengerUser, MessengerMessage
- 관계형: PARTICIPANT_IN (User → Thread), SENT (User → Message), IN_THREAD (Message → Thread)

### validators.py

입력 유효성 검사 유틸리티입니다.

```python
from fb_messenger.validators import (
    safe_resolve,
    validate_file_exists,
    validate_file_size,
    validate_zip_file,
    validate_json_path,
    PathValidationError,
    FileSizeError,
)
from pathlib import Path

# 경로 순회 방지
validated_path = safe_resolve(Path("../data"), base_dir=Path("./allowed"))

# 파일 존재 확인
validated_path = validate_file_exists(Path("./data.json"))

# 파일 크기 확인
validated_path = validate_file_size(Path("./data.json"), max_size_mb=100)

# ZIP 파일 확인
validated_path = validate_zip_file(Path("./backup.zip"))

# JSON 경로 확인
validated_path = validate_json_path(Path("./data.json"), base_dir=Path("./allowed"))
```

## 비동기 사용 패턴

대부분의 추출 및 동기화 작업은 비동기입니다:

```python
import asyncio
from fb_messenger.extractors.cdp_extractor import CDPExtractor
from fb_messenger.extractors.base import ExtractionMode
from fb_messenger.sync.neo4j_sync import MessengerSync
from fb_messenger.settings import get_settings

async def main():
    settings = get_settings()

    # CDP 추출
    extractor = CDPExtractor(settings)
    extract_result = await extractor.extract(mode=ExtractionMode.INCREMENTAL)

    # Neo4j 동기화
    syncer = MessengerSync(settings)
    sync_stats = await syncer.sync(incremental=True)

    return extract_result, sync_stats

# 결과 = asyncio.run(main())
```

## 오류 처리

```python
from fb_messenger.cdp.exceptions import (
    CDPConnectionError,
    CDPEvaluationError,
    MessengerTabNotFoundError,
)
from fb_messenger.validators import PathValidationError, FileSizeError

try:
    # 작업 수행
    pass
except CDPConnectionError as e:
    # Chrome 연결 실패
    print(f"CDP 연결 실패: {e}")
except MessengerTabNotFoundError as e:
    # Messenger 탭을 찾을 수 없음
    print(f"Messenger 탭을 찾을 수 없음: {e}")
except PathValidationError as e:
    # 경로 유효성 검사 실패
    print(f"경로 오류: {e}")
except FileSizeError as e:
    # 파일 크기 초과
    print(f"파일 크기 초과: {e}")
```

## 관련 문서

- [데이터 모델 상세](models.md)
- [추출기 API](extractors.md)
- [CDP 클라이언트](cdp.md)
- [Neo4j 동기화](sync.md)
- [설정 참조](settings.md)
