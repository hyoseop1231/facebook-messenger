# 설정 API 참조

이 문서는 fb-messenger 패키지의 설정 관리에 대한 상세 API 참조입니다.

## 개요

fb-messenger는 Pydantic Settings를 사용하여 환경 변수와 `.env` 파일에서 구성을 관리합니다.

## 설정 로드

```python
from fb_messenger.settings import get_settings, Settings

# 설정 로드 (각 호출에 새 인스턴스)
settings = get_settings()

# 또는 직접 인스턴스화
settings = Settings()
```

## 설정 그룹

### ChromeSettings

Chrome DevTools Protocol 연결 설정입니다.

```python
from fb_messenger.settings import ChromeSettings

chrome_settings = ChromeSettings(
    debug_port=18800,
)

# 또는 환경 변수에서
# CHROME_DEBUG_PORT=18800
```

| 필드 | 타입 | 기본값 | 환경 변수 | 설명 |
|------|------|--------|-----------|------|
| `debug_port` | `int` | `18800` | `CHROME_DEBUG_PORT` | Chrome 원격 디버깅 포트 |
| `debug_url` | `str` (계산됨) | `"http://localhost:18800"` | - | Chrome DevTools JSON API HTTP 엔드포인트 |

### MessengerSettings

Messenger별 식별자 및 GraphQL 구성입니다.

```python
from fb_messenger.settings import MessengerSettings

messenger_settings = MessengerSettings(
    user_id="1837396014",
    bomi_user_id="100001639370838",
    ls_graphql_doc_id="8996647210435532",
    graphql_endpoint="https://www.messenger.com/api/graphql/",
)

# 또는 환경 변수에서
# MESSENGER_USER_ID=1837396014
# MESSENGER_BOMI_USER_ID=100001639370838
# MESSENGER_LS_GRAPHQL_DOC_ID=8996647210435532
# MESSENGER_GRAPHQL_ENDPOINT=https://www.messenger.com/api/graphql/
```

| 필드 | 타입 | 기본값 | 환경 변수 | 설명 |
|------|------|--------|-----------|------|
| `user_id` | `str` | `"1837396014"` | `MESSENGER_USER_ID` | 기본 계정 소유자의 Facebook 사용자 ID |
| `bomi_user_id` | `str` | `"100001639370838"` | `MESSENGER_BOMI_USER_ID` | 대화 상대방의 Facebook 사용자 ID |
| `ls_graphql_doc_id` | `str` | `"8996647210435532"` | `MESSENGER_LS_GRAPHQL_DOC_ID` | Lightspeed GraphQL 문서 ID |
| `graphql_endpoint` | `str` | `"https://www.messenger.com/api/graphql/"` | `MESSENGER_GRAPHQL_ENDPOINT` | Messenger GraphQL API 엔드포인트 URL |

### BackupSettings

DYI 및 E2E 백업 파싱 구성입니다.

```python
from fb_messenger.settings import BackupSettings

backup_settings = BackupSettings(
    dir=Path("./messenger_backup"),
    bomi_thread="e2ee_cutover/bagbominim_10205198166633889",
    e2e_zip_name="messages.zip",
    last_timestamp_ms=1727502081898,
)

# 또는 환경 변수에서
# BACKUP_DIR=./messenger_backup
# BACKUP_BOMI_THREAD=e2ee_cutover/bagbominim_10205198166633889
# BACKUP_E2E_ZIP_NAME=messages.zip
# BACKUP_LAST_TIMESTAMP_MS=1727502081898
```

| 필드 | 타입 | 기본값 | 환경 변수 | 설명 |
|------|------|--------|-----------|------|
| `dir` | `Path` | `Path("./messenger_backup")` | `BACKUP_DIR` | Facebook 백업 ZIP 파일이 있는 루트 디렉토리 |
| `bomi_thread` | `str` | `"e2ee_cutover/bagbominim_10205198166633889"` | `BACKUP_BOMI_THREAD` | DYI 백업 ZIP 내의 스레드 경로 식별자 |
| `e2e_zip_name` | `str` | `"messages.zip"` | `BACKUP_E2E_ZIP_NAME` | E2E 암호화된 백업 ZIP의 파일 이름 |
| `last_timestamp_ms` | `int` | `1727502081898` | `BACKUP_LAST_TIMESTAMP_MS` | 백업 데이터의 마지막 메시지 타임스탬프(ms) |

### Neo4jSettings

Neo4j 그래프 데이터베이스 연결 설정(선택 사항)입니다.

```python
from fb_messenger.settings import Neo4jSettings

neo4j_settings = Neo4jSettings(
    uri="bolt://localhost:7687",
    user="neo4j",
    password="password",
)

# 또는 환경 변수에서
# NEO4J_URI=bolt://localhost:7687
# NEO4J_USER=neo4j
# NEO4J_PASSWORD=password
```

| 필드 | 타입 | 기본값 | 환경 변수 | 설명 |
|------|------|--------|-----------|------|
| `uri` | `str \| None` | `None` | `NEO4J_URI` | Neo4j 연결 URI |
| `user` | `str \| None` | `None` | `NEO4J_USER` | Neo4j 인증 사용자 이름 |
| `password` | `str \| None` | `None` | `NEO4J_PASSWORD` | Neo4j 인증 비밀번호 |

#### is_configured 속성

```python
if settings.neo4j.is_configured:
    print("Neo4j가 구성됨")
else:
    print("Neo4j가 구성되지 않음 (선택 사항)")
```

모든 필드가 설정된 경우 `True`를 반환합니다.

### LoggingSettings

구조화된 로깅 구성입니다.

```python
from fb_messenger.settings import LoggingSettings

logging_settings = LoggingSettings(
    level="INFO",
    format="console",
)

# 또는 환경 변수에서
# LOG_LEVEL=INFO
# LOG_FORMAT=console
```

| 필드 | 타입 | 기본값 | 환경 변수 | 설명 |
|------|------|--------|-----------|------|
| `level` | `str` | `"INFO"` | `LOG_LEVEL` | 로깅 수준 (DEBUG, INFO, WARNING, ERROR, CRITICAL) |
| `format` | `Literal["console", "json"]` | `"console"` | `LOG_FORMAT` | 로그 출력 형식: 개발용 'console', 프로덕션용 'json' |

### Settings

모든 설정을 집계하는 루트 애플리케이션 설정입니다.

```python
from fb_messenger.settings import Settings

settings = Settings()

# 하위 설정 그룹 액세스
chrome_debug_port = settings.chrome.debug_port
user_id = settings.messenger.user_id
backup_dir = settings.backup.dir
neo4j_uri = settings.neo4j.uri
log_level = settings.logging.level

# 경로 설정
output_dir = settings.output_dir
media_dir = settings.media_dir
master_file = settings.master_file
```

| 필드 | 타입 | 기본값 | 환경 변수 | 설명 |
|------|------|--------|-----------|------|
| `chrome` | `ChromeSettings` | (기본값 참조) | `CHROME_*` | CDP 연결 설정 |
| `messenger` | `MessengerSettings` | (기본값 참조) | `MESSENGER_*` | Messenger별 설정 |
| `backup` | `BackupSettings` | (기본값 참조) | `BACKUP_*` | 백업 파싱 설정 |
| `neo4j` | `Neo4jSettings` | (기본값 참조) | `NEO4J_*` | Neo4j 연결 설정 |
| `logging` | `LoggingSettings` | (기본값 참조) | `LOG_*` | 로깅 구성 |
| `output_dir` | `Path` | `Path("./output")` | `OUTPUT_DIR` | 모든 출력 데이터 파일의 루트 디렉토리 |

#### 계산된 속성

```python
# 미디어 디렉토리 (output_dir 내)
media_dir = settings.media_dir  # ./output/media

# 마스터 파일 경로
master_file = settings.master_file  # ./output/backup_bomi_all.json
```

#### 메서드

##### ensure_directories()

출력 및 미디어 디렉토리가 없으면 생성합니다.

```python
def ensure_directories(self) -> None:
    """출력 및 미디어 디렉토리가 없으면 생성합니다."""
```

**사용 예시:**
```python
settings = Settings()
settings.ensure_directories()

# 이제 파일을 안전하게 생성할 수 있습니다
with open(settings.output_dir / "data.json", "w") as f:
    json.dump(data, f)
```

## .env 파일

`.env` 파일을 사용하여 구성을 관리합니다:

```bash
# .env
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

## 환경 변수 우선순위

1. 환경 변수 (최우선)
2. `.env` 파일 값
3. 기본값

## 중첩 설정

환경 변수로 중첩 설정에 액세스:

```bash
# 이중 밑줄 표기법 사용
MESSENGER__USER_ID=1837396014
BACKUP__DIR=./messenger_backup
NEO4J__URI=bolt://localhost:7687
```

## 설정 검증

Pydantic은 자동으로 설정을 검증합니다:

```python
from pydantic import ValidationError

try:
    settings = Settings()
except ValidationError as e:
    print(f"설정 오류: {e}")
```

## 사용 패턴

### 기본 사용

```python
from fb_messenger.settings import get_settings

settings = get_settings()

# 설정 사용
output_dir = settings.output_dir
debug_port = settings.chrome.debug_port

# 디렉토리 생성
settings.ensure_directories()
```

### 선택적 Neo4j

```python
from fb_messenger.settings import get_settings

settings = get_settings()

# Neo4j가 구성되었는지 확인
if settings.neo4j.is_configured:
    print(f"Neo4j URI: {settings.neo4j.uri}")
    # Neo4j 작업 수행
else:
    print("Neo4j가 구성되지 않음, 건너뜀")
```

### 사용자 정의 설정

```python
from fb_messenger.settings import Settings

# 사용자 정의 설정
settings = Settings(
    output_dir=Path("./custom_output"),
    chrome=ChromeSettings(debug_port=9222),
)

# 또는 환경 변수를 통해
import os
os.environ["OUTPUT_DIR"] = "./custom_output"
os.environ["CHROME_DEBUG_PORT"] = "9222"

settings = Settings()
```

### 구성 내보내기

```python
import json
from fb_messenger.settings import get_settings

settings = get_settings()

# 딕셔너리로 내보내기
config_dict = settings.model_dump()

# JSON으로 내보내기
config_json = settings.model_dump_json(indent=2)

# 특정 필드만 내보내기
chrome_config = settings.chrome.model_dump()
```

## 타입 힌트

모든 설정은 타입 힌트를 포함하므로 IDE 자동 완성을 지원합니다:

```python
settings: Settings = get_settings()

# 타입 안전한 액세스
port: int = settings.chrome.debug_port
uri: str | None = settings.neo4j.uri
```

## 관련 문서

- [API 개요](api-overview.md)
- [데이터 모델](models.md)
- [추출기 API](extractors.md)
- [Sync API](sync.md)
