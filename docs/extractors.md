# 추출기 API 참조

이 문서는 fb-messenger 패키지의 데이터 추출기에 대한 상세 API 참조입니다.

## 개요

fb-messenger는 세 가지 데이터 소스에서 메시지를 추출할 수 있습니다:

1. **DYI 백업**: Facebook의 "Download Your Information" 기능으로 다운로드한 사전 E2E 암호화 백업
2. **E2E 백업**: E2E 암호화 이후의 Facebook 백업
3. **DOM 스크래핑**: Chrome DevTools Protocol을 통해 실시간으로 Messenger 웹 인터페이스에서 추출

## 공통 인터페이스

모든 추출기는 `Extractor` 프로토콜을 구현합니다:

```python
from fb_messenger.extractors.base import Extractor, ExtractionMode, ExtractResult
```

### ExtractionMode

추출 범위를 결정하는 열거형입니다.

| 값 | 설명 |
|------|------|
| `ExtractionMode.FULL` | 필터링 없이 모든 메시지 추출 |
| `ExtractionMode.INCREMENTAL` | 마지막 기록된 타임스탬프 이후의 메시지만 추출 |
| `ExtractionMode.RECENT` | E2E 암호화 시작일 이후의 메시지만 추출 |

### ExtractResult

추출 결과 컨테이너입니다.

| 필드 | 타입 | 설명 |
|------|------|------|
| `data` | `ThreadData` | 추출된 스레드 데이터와 모든 메시지 |
| `source` | `str` | 추출 소스 식별자 (예: "dyi", "e2e", "dom_scraping") |
| `message_count` | `int` | 추출된 총 메시지 수 |
| `metadata` | `dict[str, Any]` | 추가 추출 메타데이터 (타이밍, 오류 등) |

## BackupParser

Facebook 백업 ZIP 파일(DYI 및 E2E)을 파싱합니다.

```python
from fb_messenger.extractors.backup_parser import BackupParser
from fb_messenger.settings import get_settings

settings = get_settings()
parser = BackupParser(settings)
result = parser.parse()
```

### 생성자

```python
BackupParser(settings: Settings)
```

- `settings`: 애플리케이션 설정 인스턴스

### 메서드

#### parse()

모든 백업 ZIP을 파싱하고 통합 결과를 반환합니다.

```python
def parse() -> ExtractResult:
    """모든 백업 ZIP을 파싱하고 통합 결과를 반환합니다.

    Returns:
        ExtractResult: 파싱된 모든 메시지가 포함된 추출 결과
    """
```

**사용 예시:**
```python
result = parser.parse()
print(f"총 {result.message_count}개의 메시지를 파싱했습니다")
print(f"DYI: {result.metadata.get('dyi_count', 0)}개")
print(f"E2E: {result.metadata.get('e2e_count', 0)}개")
```

#### parse_dyi_zips()

DYI 백업 ZIP 파일을 파싱합니다.

```python
def parse_dyi_zips(self, zip_files: list[Path]) -> list[dict[str, Any]]:
    """DYI 백업 ZIP 파일을 파싱합니다.

    Args:
        zip_files: DYI 백업 ZIP 파일 경로 목록

    Returns:
        DYI 형식의 원시 메시지 딕셔너리 목록
    """
```

**사용 예시:**
```python
from pathlib import Path

zip_files = [Path("./messenger_backup/backup1.zip")]
dyi_messages = parser.parse_dyi_zips(zip_files)
print(f"DYI 메시지 {len(dyi_messages)}개를 파싱했습니다")
```

#### parse_e2e_zip()

E2E 암호화된 ZIP 파일을 파싱합니다.

```python
def parse_e2e_zip(self, zip_path: Path) -> list[dict[str, Any]]:
    """E2E 암호화된 ZIP 파일을 파싱합니다.

    Args:
        zip_path: E2E 백업 ZIP 파일 경로

    Returns:
        E2E 형식(camelCase 키)의 원시 메시지 딕셔너리 목록
    """
```

**사용 예시:**
```python
e2e_messages = parser.parse_e2e_zip(Path("./messenger_backup/messages.zip"))
print(f"E2E 메시지 {len(e2e_messages)}개를 파싱했습니다")
```

#### find_message_files()

ZIP 아카이브 내에서 메시지 파일을 검색합니다.

```python
def find_message_files(self, zip_path: Path) -> list[str]:
    """ZIP 아카이브 내에서 메시지 파일을 검색합니다.

    Args:
        zip_path: 검색할 ZIP 파일 경로

    Returns:
        정렬된 메시지 JSON 파일의 내부 ZIP 경로 목록
    """
```

#### collect_media_paths()

DYI ZIP에서 미디어 파일 경로를 수집합니다.

```python
def collect_media_paths(self, zip_path: Path) -> dict[str, list[str]]:
    """DYI ZIP에서 미디어 파일 경로를 수집합니다.

    Args:
        zip_path: DYI 백업 ZIP 파일 경로

    Returns:
        미디어 유형을 내부 ZIP 경로 목록에 매핑하는 딕셔너리
    """
```

### 사용 예시

```python
from fb_messenger.extractors.backup_parser import BackupParser
from fb_messenger.settings import get_settings
from pathlib import Path

settings = get_settings()
parser = BackupParser(settings)

# 모든 백업 파싱
result = parser.parse()

# 결과 액세스
thread_data = result.data
messages = thread_data.messages

# 메시지 반복
for message in messages:
    print(f"{message.sender}: {message.text[:50]}...")

# 미디어 통계
media_counts = thread_data.media_counts
print(f"사진: {media_counts.get('photos', 0)}개")
print(f"비디오: {media_counts.get('videos', 0)}개")
print(f"오디오: {media_counts.get('audio_files', 0)}개")

# 소스별 통계
source_counts = thread_data.source_counts
print(f"DYI: {source_counts.get('dyi', 0)}개")
print(f"E2E: {source_counts.get('e2e', 0)}개")
```

## CDPExtractor

Chrome DevTools Protocol을 통해 실시간으로 메시지를 추출합니다.

```python
from fb_messenger.extractors.cdp_extractor import CDPExtractor
from fb_messenger.extractors.base import ExtractionMode
from fb_messenger.settings import get_settings

settings = get_settings()
extractor = CDPExtractor(settings)
result = await extractor.extract(mode=ExtractionMode.INCREMENTAL)
```

### 생성자

```python
CDPExtractor(settings: Settings)
```

- `settings`: 애플리케이션 설정 인스턴스

### 메서드

#### extract()

비동기적으로 메시지를 추출합니다.

```python
async def extract(
    self,
    mode: ExtractionMode = ExtractionMode.FULL,
    since_timestamp_ms: int | None = None,
) -> ExtractResult:
    """비동기적으로 메시지를 추출합니다.

    Args:
        mode: 추출 범위 (full, incremental, recent)
        since_timestamp_ms: 증분 모드용 타임스탬프(ms)

    Returns:
        추출 결과와 메시지 데이터
    """
```

**사용 예시:**
```python
import asyncio

async def extract_messages():
    settings = get_settings()
    extractor = CDPExtractor(settings)

    # 증분 추출
    result = await extractor.extract(mode=ExtractionMode.INCREMENTAL)

    # 전체 추출
    result = await extractor.extract(mode=ExtractionMode.FULL)

    # 특정 타임스탬프 이후 추출
    result = await extractor.extract(
        mode=ExtractionMode.INCREMENTAL,
        since_timestamp_ms=1727502081898,
    )

    return result

# result = asyncio.run(extract_messages())
```

### CDP 추출을 위한 사전 요구사항

1. Chrome을 원격 디버깅 포트로 시작하세요:

**macOS/Linux:**
```bash
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=18800
```

**Windows:**
```cmd
"C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=18800
```

2. Chrome에서 https://www.messenger.com을 열고 대화로 이동하세요

3. 추출 스크립트를 실행하세요

### 사용 예시

```python
import asyncio
from fb_messenger.extractors.cdp_extractor import CDPExtractor
from fb_messenger.extractors.base import ExtractionMode
from fb_messenger.settings import get_settings

async def main():
    settings = get_settings()
    extractor = CDPExtractor(settings)

    # 최근 메시지 추출
    result = await extractor.extract(mode=ExtractionMode.RECENT)

    # 결과 처리
    print(f"소스: {result.source}")
    print(f"메시지 수: {result.message_count}")

    for message in result.data.messages:
        # 미디어가 있는 메시지만 필터링
        if message.photos or message.videos:
            print(f"미디어: {message.sender} - {message.text[:30]}...")

        # 특정 발신자 필터링
        if message.sender == "마눌":
            print(f"마눌: {message.text}")

    return result

# 결과 = asyncio.run(main())
```

## 추출 모드 비교

| 모드 | 설명 | 사용 사례 |
|------|------|---------|
| `FULL` | 모든 메시지 추출 | 초기 추출, 완전한 데이터베이스 재구축 |
| `INCREMENTAL` | 마지막 추출 이후의 메시지만 추출 | 정기 업데이트, 새 메시지 동기화 |
| `RECENT` | E2E 암호화 시작일 이후의 메시지만 추출 | E2E 기간 데이터 빠른 액세스 |

## 데이터 소스 형식 비교

### DYI 백업 형식

- **키 형식**: snake_case (예: `sender_name`, `timestamp_ms`)
- **인코딩**: UTF-8이 Latin-1으로 잘못 인코딩됨
- **미디어**: 개별 필드 (photos, videos, audio_files, gifs, files)
- **스티커**: 단일 `sticker` 객체
- **공유**: `share` 객체

### E2E 백업 형식

- **키 형식**: camelCase (예: `senderName`, `timestamp`)
- **인코딩**: 올바른 UTF-8
- **미디어**: 통합 `media` 배열
- **메시지 유형**: `type` 필드 (text, sticker, share 등)
- **반응**: `reactions` 배열

### DOM 스크래핑 형식

- **키 형식**: camelCase (예: `senderName`, `timestamp`)
- **소스**: HTML DOM에서 직접 추출
- **미디어**: `src` 속성이 있는 개별 배열 (images, videos, audios)
- **링크**: `links` 배열
- **표시 필드**: `timeText`, `dateHeader`

## 오류 처리

```python
from fb_messenger.cdp.exceptions import (
    CDPConnectionError,
    CDPEvaluationError,
    MessengerTabNotFoundError,
)

async def safe_extract():
    try:
        extractor = CDPExtractor(settings)
        result = await extractor.extract(mode=ExtractionMode.INCREMENTAL)
        return result
    except MessengerTabNotFoundError as e:
        print(f"Messenger 탭을 찾을 수 없음: {e}")
        print("Chrome에서 https://www.messenger.com을 열고 다시 시도하세요")
    except CDPConnectionError as e:
        print(f"CDP 연결 실패: {e}")
        print("Chrome이 원격 디버깅 포트에서 실행 중인지 확인하세요")
    except CDPEvaluationError as e:
        print(f"JavaScript 평가 실패: {e}")
```

## 성능 팁

1. **DYI 백업 파싱**: 대용량 ZIP 파일의 경우 처음에 더 오래 걸리지만 후속 실행은 더 빠릅니다
2. **CDP 추출**: 네트워크 대기 시간과 페이지 로드 시간에 따라 다릅니다
3. **증분 모드**: 마지막 타임스탬프 이후의 메시지만 추출하므로 더 빠릅니다
4. **메시지 필터링**: 추출 후 클라이언트 측 필터링이 더 효율적일 수 있습니다

## 관련 문서

- [API 개요](api-overview.md)
- [데이터 모델](models.md)
- [CDP 클라이언트](cdp.md)
- [설정 참조](settings.md)
