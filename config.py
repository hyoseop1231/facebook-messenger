"""Facebook Messenger 추출 설정"""

CHROME_DEBUG_PORT = 18800
CHROME_DEBUG_URL = f"http://localhost:{CHROME_DEBUG_PORT}"

# 브라우저 모드: "headless" 또는 "headful"
CHROME_MODE = "headful"  # "headful"로 설정하면 GUI 브라우저 실행 (최초 로그인용)

# 로그인 정보
USER_EMAIL = "hyoseop1231@gmail.com"
USER_PASSWORD = "#Wjftpalska9914k"

# Messenger 탭 ID
MESSENGER_TAB_ID = "074CB932227C79C39903D167972F28C9"
MESSENGER_WS_URL = f"ws://localhost:{CHROME_DEBUG_PORT}/devtools/page/{MESSENGER_TAB_ID}"

# 사용자 정보
USER_ID = "1837396014"  # 효섭
BOMI_USER_ID = "100001639370838"  # 마눌 (박보미)

# Lightspeed GraphQL
LS_GRAPHQL_DOC_ID = "8996647210435532"
GRAPHQL_ENDPOINT = "https://www.messenger.com/api/graphql/"

# 출력 경로
OUTPUT_DIR = "/Users/hyoseop1231/Development/facebook-messenger/output"
MEDIA_DIR = f"{OUTPUT_DIR}/media"
