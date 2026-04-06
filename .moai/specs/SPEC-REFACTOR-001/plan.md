# SPEC-REFACTOR-001: Implementation Plan

## Phase 1: Package Structure & Foundation (T-R-01 ~ T-R-05)

### T-R-01: Create package directory structure
- `src/fb_messenger/` 패키지 디렉토리 구조 생성
- `__init__.py` 파일 생성
- 하위 패키지: cdp/, extractors/, processing/, sync/, models/

### T-R-02: Create pyproject.toml
- 프로젝트 메타데이터 정의
- 의존성 관리 (aiohttp, websockets, pydantic, structlog, click)
- 개발 의존성 (ruff, mypy, pytest)
- 빌드 설정 (hatchling 또는 setuptools)
- ruff, mypy 설정 포함

### T-R-03: Refactor MessengerCDPClient
- 기존 cdp_client.py → src/fb_messenger/cdp/client.py
- Type hints 추가
- Async context manager 패턴 강화
- 재시도 로직 (exponential backoff)
- 에러 처리 개선 (커스텀 예외 클래스)

### T-R-04: Create settings system
- config.py → src/fb_messenger/settings.py
- Pydantic BaseSettings 기반 설정 관리
- 환경변수 및 .env 파일 지원
- Chrome 포트, 사용자 ID, 출력 경로 등 모든 하드코딩 값 이동
- .env.example 템플릿 생성

### T-R-05: Setup structured logging
- structlog 기반 로깅 설정
- JSON 포맷 출력 지원
- 콘솔/파일 동시 출력
- 로그 레벨 환경변수 제어

## Phase 2: Extraction Script Consolidation (T-R-06 ~ T-R-11)

### T-R-06: Define Extractor interface
- `src/fb_messenger/extractors/base.py`
- Protocol 또는 ABC 기반 인터페이스
- 공통 메서드: extract(), get_messages(), normalize()
- 타입 정의: ExtractResult, ExtractConfig

### T-R-07: Create CDPExtractor
- 6개 스크립트의 CDP 추출 로직 통합
- Strategy Pattern 적용
  - FullExtractionStrategy: 전체 메시지 추출
  - IncrementalStrategy: 마지막 타임스탬프 이후만 추출
  - RecentOnlyStrategy: E2E 이후 메시지만 추출
- 기존 JavaScript 코드 보존 (js/ 디렉토리 또는 인라인 유지)
- find_messenger_tab() 중복 제거
- scroll_to_load_all() 통합

### T-R-08: Refactor BackupParser
- parse_backup.py → src/fb_messenger/extractors/backup_parser.py
- DYI ZIP + E2E ZIP 통합 처리
- fix_encoding() 함수 보존
- Type hints 추가
- 구조화된 반환 타입 (Pydantic 모델)

### T-R-09: Create MessageMerger
- merge_messages.py + update.py 병합 로직 통합
- src/fb_messenger/processing/merger.py
- 중복 제거 알고리즘: timestamp_ms + text[:200] 기반
- 버전 백업 생성 로직
- 증분 업데이트 지원

### T-R-10: Extract SenderDetector
- 발신자 감지 로직을 별도 모듈로 분리
- src/fb_messenger/processing/sender.py
- 3가지 감지 전략:
  1. aria-label 파싱
  2. 버블 위치 분석
  3. 프로필 이미지 기반
- 폴백 체인 구현

### T-R-11: Create MessageNormalizer
- src/fb_messenger/processing/normalizer.py
- DYI/E2E/DOM 3가지 소스 포맷을 통합 스키마로 변환
- 타임스탬프 정규화 (ms ↔ ISO 8601)
- 발신자 이름 표준화
- 미디어 참조 정규화

## Phase 3: Neo4j Separation & CLI (T-R-12 ~ T-R-16)

### T-R-12: Define GraphStore interface
- src/fb_messenger/sync/graph_store.py
- Protocol 기반 인터페이스
- 메서드: sync_messages(), sync_thread(), get_last_sync_ts()
- Kitech_mail 의존성 완전 분리

### T-R-13: Refactor Neo4jSync
- messenger_ontology_sync.py → src/fb_messenger/sync/neo4j_sync.py
- GraphStore Protocol 구현
- python-dotenv 기반 자격 증명 로드
- 배치 처리 최적화
- 증분 동기화 개선

### T-R-14: Implement CLI entry point
- src/fb_messenger/__main__.py
- click 또는 typer 기반 CLI
- 서브커맨드:
  - `extract` - CDP 추출 (--mode full/incremental/recent)
  - `parse` - DYI 백업 파싱 (--zip-path)
  - `merge` - 데이터 병합
  - `sync` - Neo4j 동기화
  - `update` - 전체 파이프라인 (extract → merge → sync)

### T-R-15: Update periodic_sync.sh
- 새 패키지 구조 반영
- `python -m fb_messenger update` 사용
- 환경변수 설정 (.env 로드)

### T-R-16: Remove legacy scripts
- extract_messages.py 삭제
- extract_bomi.py 삭제
- extract_final.py 삭제
- extract_v2.py 삭제
- extract_recent.py 삭제
- 기존 config.py 삭제
- update.py의 로직이 CDPExtractor + MessageMerger로 완전 이전 확인 후 삭제

## Execution Order

```
Phase 1: T-R-01 → T-R-02 → T-R-03 (CDP) + T-R-04 (Settings) + T-R-05 (Logging) [parallel]
Phase 2: T-R-06 → T-R-07 + T-R-08 [parallel] → T-R-09 + T-R-10 + T-R-11 [parallel]
Phase 3: T-R-12 → T-R-13 → T-R-14 → T-R-15 → T-R-16
```

## Quality Gates

- All type hints pass `mypy --strict`
- All files pass `ruff check` with zero errors
- No hardcoded absolute paths
- No direct Kitech_mail imports
- No print() statements (structlog only)
- All existing functionality preserved (behavioral equivalence)
