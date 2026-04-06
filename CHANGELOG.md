# Changelog

이 프로젝트의 모든 주요 변경 사항이 기록됩니다.

## [0.1.0] - 2026-02-09

### 추가된 기능

#### 데이터 모델
- **Message 모델**: Facebook Messenger 메시지를 위한 통합 Pydantic 모델
- **ThreadData 모델**: 대화 스레드 데이터를 위한 상위 수준 모델
- **MediaItem 모델**: 사진, 비디오, 오디오, GIF 및 스티커를 위한 미디어 첨부 파일 모델
- **FileItem 모델**: 파일 첨부 모델
- **ShareItem 모델**: 공유 링크 모델
- **ReactionItem 모델**: 메시지 반응 모델
- **LinkItem 모델**: 하이퍼링크 모델

#### 추출기
- **BackupParser**: Facebook DYI 백업 ZIP 파일 파싱 (E2E 암호화 이전)
- **BackupParser**: E2E 암호화된 백업 ZIP 파일 파싱 (E2E 암호화 이후)
- **CDPExtractor**: Chrome DevTools Protocol을 통한 실시간 메시지 추출
- **ExtractionMode**: FULL, INCREMENTAL, RECENT 추출 모드

#### 데이터 처리
- **MessageNormalizer**: DYI, E2E, DOM 스크래핑 형식을 위한 메시지 정규화
- **SenderDetector**: 발신자 이름 정규화 및 라벨링
- **MessageMerger**: 여러 소스의 메시지 병합 및 중복 제거
- **incremental_merge**: 기존 마스터 데이터에 새 메시지 병합

#### CDP 클라이언트
- **MessengerCDPClient**: Chrome 원격 디버깅 프로토콜을 통한 Messenger 탭 연결
- **JavaScript 평가**: CDP Runtime.evaluate를 통한 JavaScript 실행
- **페이지 내비게이션**: URL 탐색 및 로드 완료 대기
- **DTSG 토큰 검색**: Facebook CSRF 토큰 검색
- **쿠키 검색**: Facebook 및 Messenger 도메인용 쿠키 검색

#### Neo4j 동기화
- **MessengerSync**: 메시지 데이터를 Neo4j 그래프 데이터베이스로 동기화
- **Neo4jGraphStore**: GraphStore 프로토콜의 Neo4j 구현
- **온톨로지 모델**: MessengerThread, MessengerUser, MessengerMessage 노드
- **관계형**: PARTICIPANT_IN, SENT, IN_THREAD 관계형
- **증분 동기화**: 타임스탬프 기반 필터링

#### CLI 명령어
- **fb-messenger info**: 현재 구성 및 환경 상태 표시
- **fb-messenger extract**: CDP를 통한 메시지 추출 (full/incremental/recent 모드)
- **fb-messenger parse**: Facebook DYI 백업 ZIP 파일 파싱
- **fb-messenger merge**: 백업 및 스크래핑된 데이터 병합
- **fb-messenger sync**: Neo4j 그래프 데이터베이스로 동기화
- **fb-messenger update**: 전체 업데이트 파이프라인 (extract → merge → sync)
- **fb-messenger status**: 프로젝트 상태 표시 (메시지 수, 마지막 동기화 등)

#### 구성
- **Pydantic Settings**: 환경 변수 및 .env 파일 기반 구성
- **ChromeSettings**: CDP 연결 설정
- **MessengerSettings**: Messenger별 식별자 및 GraphQL 구성
- **BackupSettings**: DYI 및 E2E 백업 구성
- **Neo4jSettings**: Neo4j 연결 설정 (선택 사항)
- **LoggingSettings**: 구조화된 로깅 구성

#### 유효성 검사
- **경로 유효성 검사**: 경로 순회 방지
- **파일 크기 유효성 검사**: 최대 파일 크기 제한 (100MB)
- **ZIP 파일 유효성 검사**: 유효한 ZIP 아카이브 확인
- **JSON 경로 유효성 검사**: 결합된 경로, 크기 및 존재 확인

#### 로깅
- **구조화된 로깅**: structlog 기반 구조화된 로깅
- **콘솔 및 JSON 형식**: 개발용 콘솔, 프로덕션용 JSON 형식
- **구성 가능한 로그 수준**: DEBUG, INFO, WARNING, ERROR, CRITICAL

### 품질

- **테스트 커버리지**: 90.51% (목표: 85%)
- **타입 검사**: mypy strict 모드, 0개의 타입 오류
- **린팅**: Ruff, 0개의 오류 및 경고
- **테스트 수**: 159개 테스트, 100% 통과

### 문서

- **README.md**: 포괄적인 사용 가이드 (한국어)
- **CHANGELOG.md**: 버전별 변경 사항 기록
- **API 문서**: Pydantic 모델 및 함수에 대한 docstring

### 의존성

- aiohttp>=3.9.0
- websockets>=12.0
- pydantic>=2.9.0
- pydantic-settings>=2.0.0
- structlog>=24.0.0
- click>=8.1.0

### 개발 의존성

- ruff>=0.8.0 (린팅 및 포맷팅)
- mypy>=1.13.0 (타입 검사)
- pytest>=8.0.0 (테스트 프레임워크)
- pytest-asyncio>=0.24.0 (비동기 테스트)
- pytest-cov>=5.0.0 (커버리지 보고)

### 선택적 의존성

- neo4j>=5.0.0 (그래프 동기화용)

---

## [Unreleased]

### 계획된 기능

- 추가적인 미디어 유형 지원 (음성 메모, 스티커 팩)
- 대화 내보내기 형식 (JSON, CSV, Markdown)
- 메시지 검색 및 필터링 기능
- 대화 통계 및 분석 도구
- 웹 대시보드 인터페이스
- 추가 그래프 데이터베이스 지원 (ArangoDB, Amazon Neptune)

---

## 버전 관리 규칙

이 프로젝트는 [시맨틱 버전 관리](https://semver.org/lang/ko/)를 따릅니다.

- **MAJOR**: 하위 호환되지 않는 API 변경
- **MINOR**: 하위 호환되는 기능 추가
- **PATCH**: 하위 호환되는 버그 수정

---

## 변경 유형

- **추가된 기능**: 새로운 기능
- **변경된 기능**: 기존 기능의 변경
- **더 이상 사용되지 않음**: 곧 제거될 기능
- **제거됨**: 제거된 기능
- **버그 수정**: 버그 수정
- **보안**: 보안 취약점 수정
