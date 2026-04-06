# CDP 클라이언트 API 참조

이 문서는 Chrome DevTools Protocol(CDP) 클라이언트에 대한 상세 API 참조입니다.

## 개요

`MessengerCDPClient`는 Chrome 원격 디버깅 프로토콜을 통해 Messenger 웹 인터페이스와 상호작용할 수 있는 비동기 클라이언트입니다.

## MessengerCDPClient

```python
from fb_messenger.cdp.client import MessengerCDPClient
```

### 생성자

```python
MessengerCDPClient(debug_port: int | None = None)
```

- `debug_port`: Chrome 원격 디버깅 포트 (기본값: settings에서 18800)

### 비동기 컨텍스트 관리자

```python
async with MessengerCDPClient() as client:
    # 클라이언트 사용
    result = await client.evaluate("document.title")
```

진입 시 자동으로 연결하고 종료 시 연결을 닫습니다.

## 메서드

### connect()

Messenger 탭에 연결하고 지수 백오프로 재시도합니다.

```python
async def connect(self) -> MessengerCDPClient:
    """Messenger 탭에 연결합니다.

    Returns:
        self: 메서드 체이닝을 위한 self

    Raises:
        CDPConnectionError: 모든 재시도 후 연결 실패
        MessengerTabNotFoundError: Messenger 탭을 찾을 수 없음
    """
```

**사용 예시:**
```python
client = MessengerCDPClient()
await client.connect()
# 클라이언트 사용
await client.close()
```

### close()

WebSocket 연결을 닫습니다.

```python
async def close(self) -> None:
    """WebSocket 연결을 닫습니다."""
```

### reconnect()

내비게이션 후 재연결합니다.

```python
async def reconnect(self) -> None:
    """내비게이션 후 재연결합니다."""
```

**사용 예시:**
```python
await client.navigate("https://www.messenger.com/t/THREAD_ID")
await client.reconnect()
```

### evaluate()

Messenger 탭에서 JavaScript 표현식을 실행합니다.

```python
async def evaluate(self, expression: str, timeout: int = 30) -> Any:
    """JavaScript 표현식을 실행합니다.

    Args:
        expression: 실행할 JavaScript 코드
        timeout: 최대 대기 시간(초)

    Returns:
        JavaScript 반환 값 (역직렬화됨)

    Raises:
        CDPEvaluationError: CDP 호출 또는 JS 실행 실패
    """
```

**사용 예시:**
```python
# 단순 값
title = await client.evaluate("document.title")

# 복잡한 표현식
user_id = await client.evaluate(
    "require('CurrentUserInitialData').ID"
)

# 비동기 작업
messages = await client.evaluate(
    """
    (async () => {
        // 비동기 코드
        return await someAsyncFunction();
    })()
    """
)

# DOM 쿼리
element_count = await client.evaluate(
    "document.querySelectorAll('[data-testid=\"msg_container\"]')"
)
```

### navigate()

Messenger 탭을 새 URL로 내비게이션하고 로드를 대기합니다.

```python
async def navigate(self, url: str) -> None:
    """Messenger 탭을 새 URL로 내비게이션합니다.

    Args:
        url: 대상 URL
    """
```

**사용 예시:**
```python
# 스레드로 내비게이션
await client.navigate("https://www.messenger.com/t/THREAD_ID")

# 특정 대화로 내비게이션
thread_id = "100001639370838"
await client.navigate(f"https://www.messenger.com/t/{thread_id}")
```

### get_dtsg_token()

Facebook DTSG CSRF 토큰을 검색합니다.

```python
async def get_dtsg_token(self) -> Any:
    """Facebook DTSG CSRF 토큰을 검색합니다.

    Returns:
        DTSG 토큰 문자열 또는 사용 불가능한 경우 None
    """
```

**사용 예시:**
```python
dtsg = await client.get_dtsg_token()
if dtsg:
    print(f"DTSG 토큰: {dtsg}")
else:
    print("DTSG 토큰을 사용할 수 없음")
```

### get_user_info()

현재 사용자 정보를 검색합니다.

```python
async def get_user_info(self) -> Any:
    """현재 사용자 정보를 검색합니다.

    Returns:
        CurrentUserInitialData의 사용자 데이터 딕셔너리 또는 None
    """
```

**사용 예시:**
```python
user_info = await client.get_user_info()
if user_info:
    print(f"사용자 ID: {user_info.get('ID')}")
    print(f"사용자 이름: {user_info.get('name')}")
```

### get_cookies()

Facebook 및 Messenger 도메인용 쿠키를 검색합니다.

```python
async def get_cookies(self) -> list[dict[str, Any]]:
    """Facebook 및 Messenger 도메인용 쿠키를 검색합니다.

    Returns:
        Network.getCookies CDP 호출의 쿠키 딕셔너리 목록
    """
```

**사용 예시:**
```python
cookies = await client.get_cookies()
for cookie in cookies:
    if cookie.get('name') in ['xs', 'c_user']:
        print(f"{cookie['name']}: {cookie['value']}")
```

## 예외

### CDPConnectionError

CDP 연결 실패 시 발생합니다.

```python
from fb_messenger.cdp.exceptions import CDPConnectionError

try:
    await client.connect()
except CDPConnectionError as e:
    print(f"연결 실패: {e}")
```

### CDPEvaluationError

JavaScript 평가 실패 시 발생합니다.

```python
from fb_messenger.cdp.exceptions import CDPEvaluationError

try:
    result = await client.evaluate("invalidFunction()")
except CDPEvaluationError as e:
    print(f"평가 실패: {e}")
    print(f"표현식: {e.expression}")
```

### MessengerTabNotFoundError

Messenger 탭을 찾을 수 없을 때 발생합니다.

```python
from fb_messenger.cdp.exceptions import MessengerTabNotFoundError

try:
    await client.connect()
except MessengerTabNotFoundError as e:
    print(f"Messenger 탭을 찾을 수 없음: {e}")
    print("Chrome에서 messenger.com을 열고 다시 시도하세요")
```

## 사용 패턴

### 기본 사용

```python
import asyncio
from fb_messenger.cdp.client import MessengerCDPClient

async def basic_usage():
    async with MessengerCDPClient() as client:
        # 페이지 제목 가져오기
        title = await client.evaluate("document.title")
        print(f"페이지 제목: {title}")

        # 현재 URL 가져오기
        url = await client.evaluate("window.location.href")
        print(f"현재 URL: {url}")

# asyncio.run(basic_usage())
```

### 페이지 내비게이션

```python
async def navigate_and_extract():
    async with MessengerCDPClient() as client:
        # 스레드로 내비게이션
        thread_id = "100001639370838"
        await client.navigate(f"https://www.messenger.com/t/{thread_id}")

        # 페이지 로드 대기
        await asyncio.sleep(2)

        # 메시지 추출
        message_count = await client.evaluate(
            "document.querySelectorAll('[data-testid=\"msg_container\"]').length"
        )
        print(f"메시지 수: {message_count}")

# asyncio.run(navigate_and_extract())
```

### 인증 정보 추출

```python
async def extract_auth_info():
    async with MessengerCDPClient() as client:
        # DTSG 토큰
        dtsg = await client.get_dtsg_token()
        print(f"DTSG: {dtsg}")

        # 사용자 정보
        user_info = await client.get_user_info()
        print(f"사용자 ID: {user_info.get('ID') if user_info else 'N/A'}")

        # 쿠키
        cookies = await client.get_cookies()
        xs_cookie = next((c for c in cookies if c['name'] == 'xs'), None)
        print(f"XS 쿠키: {xs_cookie['value'] if xs_cookie else 'N/A'}")

# asyncio.run(extract_auth_info())
```

### 오류 처리

```python
async def safe_usage():
    try:
        async with MessengerCDPClient() as client:
            result = await client.evaluate("document.title")
            return result
    except MessengerTabNotFoundError:
        print("오류: Messenger 탭을 찾을 수 없음")
        print("해결: Chrome에서 https://www.messenger.com을 열고 다시 시도하세요")
    except CDPConnectionError:
        print("오류: Chrome에 연결할 수 없음")
        print("해결: Chrome이 --remote-debugging-port=18800로 실행 중인지 확인하세요")
    except CDPEvaluationError as e:
        print(f"오류: JavaScript 실행 실패 - {e}")
        return None

# asyncio.run(safe_usage())
```

## Chrome 시작

### macOS/Linux

```bash
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=18800
```

### Windows

```cmd
"C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=18800
```

### 사용자 프로필 지정

```bash
# 사용자 프로필 지정 (기존 Chrome 인스턴스와 분리)
chrome --remote-debugging-port=18800 --user-data-dir=/path/to/profile
```

## 팁

1. **연결 재시도**: 클라이언트는 최대 3번까지 지수 백오프로 재시도합니다
2. **페이지 로드**: 내비게이션 후 `reconnect()`를 호출하여 안정적인 연결을 보장하세요
3. **JavaScript 시간 초과**: 긴 실행 작업의 경우 `timeout` 매개변수를 늘리세요
4. **비동기 함수**: JavaScript에서 비동기 함수를 사용하는 경우 `await`를 포함하세요
5. **쿠키 추적**: 쿠키는 GraphQL 요청에 필요할 수 있습니다

## 제한 사항

1. **화면에 보이는 메시지만**: DOM 기반 추출은 현재 렌더링된 메시지만 가져올 수 있습니다
2. **수동 상호작용 필요**: 대화를 스크롤하여 더 많은 메시지를 로드해야 할 수 있습니다
3. **로그인 상태**: Chrome에 Messenger에 로그인되어 있어야 합니다

## 관련 문서

- [API 개요](api-overview.md)
- [추출기 API](extractors.md)
- [CDPExtractor](extractors.md#cdpextractor)
