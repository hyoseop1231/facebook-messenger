# Neo4j 동기화 API 참조

이 문서는 Neo4j 그래프 데이터베이스 동기화 기능에 대한 상세 API 참조입니다.

## 개요

`MessengerSync`는 추출된 Messenger 데이터를 Neo4j 그래프 데이터베이스로 동기화하여 복잡한 관계를 효율적으로 쿼리하고 분석할 수 있습니다.

## Neo4jGraphStore

GraphStore 프로토콜의 Neo4j 구현입니다.

```python
from fb_messenger.sync.neo4j_sync import Neo4jGraphStore
```

### 생성자

```python
Neo4jGraphStore(uri: str, user: str, password: str)
```

- `uri`: Neo4j 연결 URI (예: "bolt://localhost:7687")
- `user`: Neo4j 인증 사용자 이름
- `password`: Neo4j 인증 비밀번호

### 메서드

#### add_node()

노드를 추가하거나 업데이트합니다(MERGE 사용).

```python
def add_node(self, node: OntologyObject) -> None:
    """노드를 추가하거나 업데이트합니다.

    Args:
        node: 추가할 온톨로지 노드
    """
```

#### add_edge()

관계형을 추가합니다(MERGE 사용).

```python
def add_edge(self, edge: OntologyEdge) -> None:
    """관계형을 추가합니다.

    Args:
        edge: 추가할 온톨로지 관계형
    """
```

#### close()

Neo4j 드라이버 연결을 닫습니다.

```python
def close(self) -> None:
    """Neo4j 드라이버 연결을 닫습니다."""
```

### 사용 예시

```python
from fb_messenger.sync.neo4j_sync import Neo4jGraphStore
from fb_messenger.sync.graph_store import OntologyObject, OntologyEdge
from datetime import datetime, UTC

# 그래프 저장소 생성
store = Neo4jGraphStore(
    uri="bolt://localhost:7687",
    user="neo4j",
    password="password",
)

# 노드 추가
now = datetime.now(tz=UTC).isoformat()
user_node = OntologyObject(
    id="user_123",
    type="MessengerUser",
    properties={"name": "박보미"},
    created_at=now,
    updated_at=now,
)
store.add_node(user_node)

# 관계형 추가
edge = OntologyEdge(
    source="user_123",
    target="thread_456",
    relation="PARTICIPANT_IN",
    properties={},
    created_at=now,
)
store.add_edge(edge)

# 연결 닫기
store.close()
```

## MessengerSync

Messenger 데이터를 Neo4j로 동기화합니다.

```python
from fb_messenger.sync.neo4j_sync import MessengerSync
from fb_messenger.settings import get_settings
```

### 생성자

```python
MessengerSync(settings: Settings)
```

- `settings`: 애플리케이션 설정 인스턴스

### 메서드

#### sync()

Messenger 데이터를 Neo4j 그래프로 동기화합니다.

```python
async def sync(
    self,
    incremental: bool = False,
    since_ts: int | None = None,
) -> dict[str, int]:
    """Messenger 데이터를 Neo4j로 동기화합니다.

    Args:
        incremental: True인 경우 since_ts 이후의 메시지만 동기화
        since_ts: 증분 모드용 타임스탬프 임계값(ms)

    Returns:
        통계 딕셔너리: users, threads, messages, edges
    """
```

**사용 예시:**
```python
import asyncio
from fb_messenger.sync.neo4j_sync import MessengerSync
from fb_messenger.settings import get_settings

async def sync_data():
    settings = get_settings()
    syncer = MessengerSync(settings)

    # 전체 동기화
    stats = await syncer.sync(incremental=False)
    print(f"동기화 완료: {stats}")

    # 증분 동기화
    stats = await syncer.sync(
        incremental=True,
        since_ts=1727502081898,
    )
    print(f"증분 동기화 완료: {stats}")

    return stats

# stats = asyncio.run(sync_data())
```

## 온톨로지 모델

### 노드 유형

#### MessengerThread

대화 스레드 메타데이터를 나타냅니다.

```cypher
(:MessengerThread {
    id: "messenger_thread:THREAD_ID",
    name: "마눌 (박보미)",
    participants: "효섭 (Hyo-Seop Kim),마눌 (박보미)",
    total_messages: "1000",
    date_from: "2016-01-15",
    date_to: "2026-02-09",
    source: "facebook_messenger",
    created_at: "2026-02-09T...",
    updated_at: "2026-02-09T..."
})
```

#### MessengerUser

참여자 사용자 프로필을 나타냅니다.

```cypher
(:MessengerUser {
    id: "messenger_user:fb_user_12345678",
    name: "박보미",
    is_me: "false",
    source: "facebook_messenger",
    created_at: "2026-02-09T...",
    updated_at: "2026-02-09T..."
})
```

#### MessengerMessage

개별 메시지를 나타냅니다.

```cypher
(:MessengerMessage {
    id: "fb_msg_1727502081898",
    text: "안녕하세요!",
    timestamp_ms: "1727502081898",
    datetime: "2024-09-28T14:41:21",
    source: "dyi",
    thread_id: "100001639370838",
    created_at: "2026-02-09T...",
    updated_at: "2026-02-09T..."
})
```

### 관계형

#### PARTICIPANT_IN

사용자가 스레드에 참여함을 나타냅니다.

```cypher
(:MessengerUser)-[:PARTICIPANT_IN]->(:MessengerThread)
```

#### SENT

사용자가 메시지를 보냈음을 나타냅니다.

```cypher
(:MessengerUser)-[:SENT]->(:MessengerMessage)
```

#### IN_THREAD

메시지가 스레드에 속함을 나타냅니다.

```cypher
(:MessengerMessage)-[:IN_THREAD]->(:MessengerThread)
```

## Cypher 쿼리 예시

### 모든 메시지 찾기

```cypher
MATCH (m:MessengerMessage)
RETURN m
ORDER BY m.timestamp_ms DESC
LIMIT 100
```

### 특정 사용자의 메시지 찾기

```cypher
MATCH (u:MessengerUser {name: "박보미"})-[:SENT]->(m:MessengerMessage)
RETURN m
ORDER BY m.timestamp_ms DESC
```

### 특정 기간의 메시지 찾기

```cypher
MATCH (m:MessengerMessage)
WHERE m.timestamp_ms >= "1727502081898"
  AND m.timestamp_ms <= "1727502082000"
RETURN m
ORDER BY m.timestamp_ms
```

### 대화 통계

```cypher
MATCH (t:MessengerThread)-[:IN_THREAD]-(m:MessengerMessage)
RETURN t.name AS thread_name,
       count(m) AS message_count,
       min(m.timestamp_ms) AS first_message,
       max(m.timestamp_ms) AS last_message
```

### 발신자별 메시지 수

```cypher
MATCH (u:MessengerUser)-[:SENT]->(m:MessengerMessage)
RETURN u.name AS sender,
       count(m) AS message_count
ORDER BY message_count DESC
```

### 미디어가 포함된 메시지 찾기

```cypher
MATCH (m:MessengerMessage)
WHERE m.text CONTAINS "http"
RETURN m
ORDER BY m.timestamp_ms DESC
```

## 설정

Neo4j 연결은 `settings.py`에서 구성합니다.

```python
from fb_messenger.settings import get_settings

settings = get_settings()

# Neo4j가 구성되었는지 확인
if settings.neo4j.is_configured:
    print(f"Neo4j URI: {settings.neo4j.uri}")
    print(f"Neo4j 사용자: {settings.neo4j.user}")
else:
    print("Neo4j가 구성되지 않음")
```

### 환경 변수

```bash
# .env 파일
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password
```

## 동기화 통계

`sync()` 메서드는 다음 통계를 반환합니다:

```python
{
    "users": 2,       # 생성된 사용자 노드 수
    "threads": 1,     # 생성된 스레드 노드 수
    "messages": 1000, # 생성된 메시지 노드 수
    "edges": 2003     # 생성된 관계형 수
}
```

## 그래프 시각화

Neo4j Browser에서 그래프를 시각화할 수 있습니다:

1. Neo4j Browser 열기: http://localhost:7474
2. 로그인: neo4j / your_password
3. 쿼리 실행:
```cypher
MATCH path = (u:MessengerUser)-[:SENT]->(m:MessengerMessage)-[:IN_THREAD]->(t:MessengerThread)
RETURN path
LIMIT 100
```

## 증분 동기화

증분 동기화는 마지막 동기화 이후의 새 메시지만 동기화합니다:

```python
async def incremental_sync():
    settings = get_settings()
    syncer = MessengerSync(settings)

    # 마지막 동기화 타임스탬프 자동 감지
    stats = await syncer.sync(incremental=True)

    # 또는 명시적 타임스탬프 지정
    stats = await syncer.sync(
        incremental=True,
        since_ts=1727502081898,
    )

    return stats

# stats = asyncio.run(incremental_sync())
```

## 오류 처리

```python
async def safe_sync():
    try:
        settings = get_settings()
        syncer = MessengerSync(settings)
        stats = await syncer.sync(incremental=True)
        return stats
    except ValueError as e:
        # Neo4j가 구성되지 않음
        print(f"Neo4j 구성 오류: {e}")
    except FileNotFoundError as e:
        # 백업 파일을 찾을 수 없음
        print(f"백업 파일 오류: {e}")
    except Exception as e:
        # 기타 오류
        print(f"동기화 오류: {e}")
```

## 선택적 Neo4j

Neo4j는 선택적입니다. 구성되지 않은 경우 동기화는 건너뜁니다:

```python
# settings.neo4j.is_configured가 False인 경우
stats = await syncer.sync(incremental=True)
# stats = {"users": 0, "threads": 0, "messages": 0, "edges": 0}
```

## 성능 팁

1. **배치 처리**: 메시지는 500개 단위로 배치 처리됩니다
2. **MERGE 사용**: 노드 및 관계형은 중복 방지를 위해 MERGE 사용
3. **증분 동기화**: 새 메시지만 동기화하여 성능 향상
4. **인덱스**: 자주 쿼리하는 필드에 인덱스 생성 고려

## 관련 문서

- [API 개요](api-overview.md)
- [설정 참조](settings.md)
- [데이터 모델](models.md)
