# 데이터 모델 API 참조

이 문서는 fb-messenger 패키지의 모든 Pydantic 데이터 모델에 대한 상세 API 참조입니다.

## Message 모델

단일 Messenger 메시지를 나타내는 통합 모델입니다.

```python
from fb_messenger.models.message import Message
```

### 필드

| 필드 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `text` | `str` | `""` | 메시지 텍스트 내용 |
| `sender` | `str` | `"unknown"` | 정규화된 발신자 라벨 |
| `sender_name` | `str` | `""` | 원래 발신자 표시 이름 |
| `timestamp_ms` | `int` | `0` | 에포크 이후 밀리초 단위 타임스탬프 |
| `datetime` | `str \| None` | `None` | ISO 8601 형식의 타임스탬프 문자열 |
| `source` | `str` | `""` | 데이터 소스 식별자 ("dyi", "e2e", "dom_scraping") |
| `photos` | `list[MediaItem] \| None` | `None` | DYI 백업 사진 첨부 |
| `videos` | `list[MediaItem] \| None` | `None` | 비디오 첨부 |
| `images` | `list[MediaItem] \| None` | `None` | DOM 스크래핑 이미지 요소 |
| `audio_files` | `list[MediaItem] \| None` | `None` | DYI 오디오 파일 |
| `audios` | `list[MediaItem] \| None` | `None` | DOM 오디오 요소 |
| `gifs` | `list[MediaItem] \| None` | `None` | GIF 첨부 |
| `files` | `list[FileItem] \| None` | `None` | 파일 첨부 |
| `sticker` | `MediaItem \| None` | `None` | DYI 단일 스티커 |
| `stickers` | `list[MediaItem] \| None` | `None` | DOM 스티커 요소 |
| `share` | `ShareItem \| None` | `None` | 공유 링크 |
| `reactions` | `list[ReactionItem] \| None` | `None` | 메시지 반응 |
| `links` | `list[LinkItem] \| None` | `None` | 하이퍼링크 |
| `call_duration` | `int \| None` | `None` | 통화 시간(초) |
| `is_unsent` | `bool` | `False` | 삭제된 메시지 여부 |
| `msg_type` | `str \| None` | `None` | E2E 메시지 유형 |
| `media` | `list[MediaItem] \| None` | `None` | E2E 또는 정규화된 소스의 일반 미디어 |
| `timeText` | `str \| None` | `None` | DOM 스크래핑 시간 표시 텍스트 |
| `dateHeader` | `str \| None` | `None` | DOM 스크래핑 날짜 헤더 |

### 사용 예시

```python
from fb_messenger.models.message import Message
from fb_messenger.models.media import MediaItem

# 텍스트 메시지
message = Message(
    text="안녕하세요!",
    sender="마눌",
    sender_name="박보미",
    timestamp_ms=1727502081898,
    datetime="2024-09-28T14:41:21",
    source="dyi",
)

# 사진이 있는 메시지
message_with_photo = Message(
    text="이 사진 봐요!",
    sender="마눌",
    timestamp_ms=1727502081898,
    datetime="2024-09-28T14:41:21",
    source="dyi",
    photos=[
        MediaItem(
            uri="messages/inbox/thread/photos/123.jpg",
            creation_timestamp=1727502081,
        )
    ],
)

# JSON 직렬화
message_dict = message.model_dump()
message_json = message.model_dump_json()

# 복사
message_copy = message.model_copy(update={"text": "수정된 메시지"})
```

## ThreadData 모델

대화 스레드의 전체 데이터를 나타냅니다.

```python
from fb_messenger.models.thread import ThreadData, DateRange
```

### DateRange 필드

| 필드 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `from_date` | `str` | `""` | 시작 날짜 (ISO 8601) |
| `to_date` | `str` | `""` | 종료 날짜 (ISO 8601) |

### ThreadData 필드

| 필드 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `source` | `str` | `""` | 작업 또는 소스 식별자 |
| `thread_id` | `str` | `""` | Facebook 스레드/사용자 ID |
| `thread_name` | `str` | `""` | 대화 표시 이름 |
| `participants` | `list[str]` | `[]` | 참여자 표시 이름 목록 |
| `date_range` | `DateRange \| None` | `None` | 메시지 시간 범위 |
| `total_messages` | `int` | `0` | 총 메시지 수 |
| `sender_counts` | `dict[str, int]` | `{}` | 발신자 라벨별 메시지 수 |
| `source_counts` | `dict[str, int]` | `{}` | 데이터 소스별 메시지 수 |
| `media_counts` | `dict[str, int]` | `{}` | 유형별 미디어 항목 수 |
| `messages` | `list[Message]` | `[]` | 시간 순서의 모든 메시지 |
| `parsed_at` | `str \| None` | `None` | 백업 파싱 완료 시간 |
| `merged_at` | `str \| None` | `None` | 병합 완료 시간 |
| `updated_at` | `str \| None` | `None` | 증분 업데이트 완료 시간 |
| `extracted_at` | `str \| None` | `None` | DOM 추출 완료 시간 |

### 사용 예시

```python
from fb_messenger.models.thread import ThreadData, DateRange
from fb_messenger.models.message import Message

# 스레드 데이터 생성
thread_data = ThreadData(
    source="facebook_backup_merged",
    thread_id="100001639370838",
    thread_name="마눌 (박보미)",
    participants=["효섭 (Hyo-Seop Kim)", "마눌 (박보미)"],
    date_range=DateRange(from_date="2016-01-15", to_date="2026-02-09"),
    total_messages=1000,
    sender_counts={"마눌": 600, "효섭": 400},
    source_counts={"dyi": 900, "dom_scraping": 100},
    messages=[
        Message(
            text="안녕!",
            sender="마눌",
            timestamp_ms=1727502081898,
            datetime="2024-09-28T14:41:21",
            source="dyi",
        ),
        # ... 더 많은 메시지
    ],
)

# JSON 직렬화
thread_dict = thread_data.model_dump(exclude_none=True)
thread_json = thread_data.model_dump_json(exclude_none=True)

# 메시지 필터링
my_messages = [m for m in thread_data.messages if m.sender == "효섭"]
photo_messages = [m for m in thread_data.messages if m.photos]

# 날짜 범위 계산
first_message = thread_data.messages[0]
last_message = thread_data.messages[-1]
print(f"대화 기간: {thread_data.date_range.from_date} ~ {thread_data.date_range.to_date}")
```

## MediaItem 모델

미디어 첨부 파일(사진, 비디오, 오디오, GIF, 스티커)을 나타냅니다.

```python
from fb_messenger.models.media import MediaItem
```

### 필드

| 필드 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `uri` | `str` | `""` | 백업 또는 CDN의 리소스 URI |
| `src` | `str` | `""` | DOM 스크래핑의 직접 소스 URL |
| `width` | `int \| None` | `None` | 픽셀 단위 이미지/비디오 너비 |
| `height` | `int \| None` | `None` | 픽셀 단위 이미지/비디오 높이 |
| `creation_timestamp` | `int \| None` | `None` | DYI 메타데이터의 Unix 타임스탬프(초) |
| `label` | `str` | `""` | 액세스 가능한 라벨 또는 대체 텍스트 |
| `poster` | `str` | `""` | DOM 스크래핑의 비디오 포스터 이미지 URL |

### 사용 예시

```python
from fb_messenger.models.media import MediaItem

# 사진
photo = MediaItem(
    uri="messages/inbox/thread/photos/123.jpg",
    creation_timestamp=1727502081,
)

# 비디오
video = MediaItem(
    uri="messages/inbox/thread/videos/456.mp4",
    width=1920,
    height=1080,
    creation_timestamp=1727502085,
)

# DOM 스크래핑 이미지
dom_image = MediaItem(
    src="https://scontent-sea1-1.xx.fbcdn.net/v/t39.30808-6/...",
    width=1080,
    height=1920,
)
```

## FileItem 모델

DYI 백업 데이터의 파일 첨부를 나타냅니다.

```python
from fb_messenger.models.media import FileItem
```

### 필드

| 필드 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `uri` | `str` | `""` | 파일 리소스 URI |
| `name` | `str` | `""` | 원래 파일 이름 |

### 사용 예시

```python
from fb_messenger.models.media import FileItem

file = FileItem(
    uri="messages/inbox/thread/files/document.pdf",
    name="문서.pdf",
)
```

## ShareItem 모델

DYI 백업 데이터의 공유 링크를 나타냅니다.

```python
from fb_messenger.models.media import ShareItem
```

### 필드

| 필드 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `link` | `str` | `""` | 공유 URL |
| `text` | `str` | `""` | 공유 텍스트 또는 설명 |

### 사용 예시

```python
from fb_messenger.models.media import ShareItem

share = ShareItem(
    link="https://example.com/article",
    text="흥미로운 기사",
)
```

## ReactionItem 모델

메시지 반응을 나타냅니다.

```python
from fb_messenger.models.media import ReactionItem
```

### 필드

| 필드 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `reaction` | `str` | `""` | 반응 이모지 또는 텍스트 |
| `actor` | `str` | `""` | 반응한 사람의 이름 |

### 사용 예시

```python
from fb_messenger.models.media import ReactionItem

# 좋아요 반응
like = ReactionItem(
    reaction="\u2764\ufe0f",  # 빨간 하트
    actor="박보미",
)

# 다른 반응
reaction = ReactionItem(
    reaction="\ud83d\ude02",  # 우는 웃음 이모지
    actor="효섭",
)
```

## LinkItem 모델

DOM 스크래핑된 메시지의 하이퍼링크를 나타냅니다.

```python
from fb_messenger.models.media import LinkItem
```

### 필드

| 필드 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| `url` | `str` | `""` | 링크 URL |
| `text` | `str` | `""` | 표시되는 링크 텍스트 |

### 사용 예시

```python
from fb_messenger.models.media import LinkItem

link = LinkItem(
    url="https://example.com",
    text="클릭하세요",
)
```

## 모델 검증

모든 모델은 Pydantic을 사용하여 자동 검증됩니다:

```python
from fb_messenger.models.message import Message
from pydantic import ValidationError

try:
    # 유효한 메시지
    message = Message(
        text="안녕하세요!",
        sender="마눌",
        timestamp_ms=1727502081898,
    )
    print(f"메시지 ID: {id(message)}")
except ValidationError as e:
    print(f"검증 오류: {e}")

# 필드 제외
message_dict = message.model_dump(exclude_none=True)

# 스키마
message_schema = Message.model_json_schema()
```

## 모델 직렬화

```python
# 딕셔너리로
message_dict = message.model_dump()
message_dict = message.model_dump(exclude_none=True)
message_dict = message.model_dump(exclude={"text"})

# JSON 문자열로
message_json = message.model_dump_json()
message_json = message.model_dump_json(exclude_none=True)

# 역직렬화
message_copy = Message(**message_dict)
message_copy = Message.model_validate(message_dict)
```

## 관련 문서

- [API 개요](api-overview.md)
- [추출기 API](extractors.md)
- [설정 참조](settings.md)
