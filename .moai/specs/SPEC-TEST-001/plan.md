# SPEC-TEST-001: Implementation Plan

## Phase 1: Test Infrastructure & Core Unit Tests (T-T-01 ~ T-T-06)

### T-T-01: Configure pytest
- pyproject.toml에 [tool.pytest.ini_options] 설정
- conftest.py 생성 (공통 fixture)
- pytest-asyncio 설정 (async 테스트 지원)
- pytest-cov 설정 (커버리지 리포트)
- 테스트 디렉토리: tests/unit/, tests/integration/

### T-T-02: Create test fixtures
- tests/fixtures/ 디렉토리
- sample_dyi_messages.json - DYI 포맷 샘플 (익명화)
- sample_e2e_messages.json - E2E 포맷 샘플 (익명화)
- sample_dom_messages.json - DOM 스크래핑 포맷 샘플 (익명화)
- sample_merged.json - 병합 결과 샘플
- conftest.py에 fixture 함수 정의

### T-T-03: test_sender.py
- SenderDetector 단위 테스트
- test_detect_from_aria_label() - aria-label 파싱
- test_detect_from_bubble_position() - 버블 위치 분석
- test_detect_from_profile_image() - 프로필 이미지 기반
- test_fallback_chain() - 폴백 체인 동작
- test_unknown_sender() - 감지 불가 시 "unknown" 반환
- test_korean_name_patterns() - 한국어 이름 패턴 ("회원님이", "님의 답장")

### T-T-04: test_normalizer.py
- MessageNormalizer 단위 테스트
- test_normalize_dyi_message() - DYI 포맷 → 통합 스키마
- test_normalize_e2e_message() - E2E 포맷 → 통합 스키마
- test_normalize_dom_message() - DOM 포맷 → 통합 스키마
- test_timestamp_conversion() - ms ↔ ISO 8601
- test_sender_name_standardization() - 이름 표준화
- test_media_reference_normalization() - 미디어 참조 정규화

### T-T-05: test_merger.py
- MessageMerger 단위 테스트
- test_merge_two_sources() - 2개 소스 병합
- test_deduplicate_by_timestamp_text() - 타임스탬프+텍스트 중복 제거
- test_preserve_message_order() - 시간순 정렬 보존
- test_no_data_loss() - 데이터 손실 없음 검증
- test_merge_empty_source() - 빈 소스 처리
- test_merge_large_dataset() - 대량 데이터 병합 (10K+ 메시지)

### T-T-06: test_encoding.py
- fix_encoding() 함수 테스트
- test_latin1_to_utf8() - Latin-1 → UTF-8 변환
- test_already_utf8() - 이미 UTF-8인 문자열 보존
- test_korean_characters() - 한국어 문자 정확성
- test_emoji_encoding() - 이모지 인코딩
- test_mixed_encoding() - 혼합 인코딩 처리

## Phase 2: Integration Tests & Schema Validation (T-T-07 ~ T-T-10)

### T-T-07: test_backup_parser.py
- BackupParser 통합 테스트
- 모의 ZIP 파일 fixture 생성 (tests/fixtures/sample.zip)
- test_parse_dyi_zip() - DYI ZIP 파싱
- test_parse_e2e_zip() - E2E ZIP 파싱
- test_parse_invalid_zip() - 손상된 ZIP 처리
- test_parse_empty_zip() - 빈 ZIP 처리
- test_message_count_accuracy() - 메시지 수 정확성

### T-T-08: test_schema.py
- JSON 스키마 유효성 검사
- JSON Schema 정의 (tests/schemas/message_schema.json)
- test_output_schema_compliance() - 출력 JSON 스키마 준수
- test_required_fields_present() - 필수 필드 존재
- test_timestamp_format() - 타임스탬프 포맷 검증
- test_sender_enum_values() - 발신자 값 범위 검증

### T-T-09: test_cdp_client.py
- CDP 클라이언트 mock 테스트
- AsyncMock으로 WebSocket 통신 모의
- test_connect_to_messenger_tab() - 탭 연결
- test_evaluate_javascript() - JS 실행
- test_connection_retry() - 재시도 로직
- test_connection_failure() - 연결 실패 처리

### T-T-10: test_neo4j_sync.py
- Neo4j 동기화 mock 테스트
- GraphStore Protocol mock
- test_sync_messages_batch() - 배치 동기화
- test_incremental_sync() - 증분 동기화
- test_sync_without_neo4j() - Neo4j 없이 실행
- test_checkpoint_save_load() - 체크포인트 저장/로드

## Phase 3: Coverage & Quality Gate (T-T-11 ~ T-T-12)

### T-T-11: Configure coverage reporting
- pytest-cov 설정
- 커버리지 리포트 포맷: terminal, HTML, XML
- .coveragerc 또는 pyproject.toml [tool.coverage] 설정
- 커버리지 제외: __pycache__, tests/, scripts/

### T-T-12: Set coverage quality gate
- pyproject.toml에 최소 커버리지 85% 설정
- `--cov-fail-under=85` 옵션
- CI/CD 연동 준비 (SPEC-INFRA-001에서 사용)

## Execution Order

```
Phase 1: T-T-01 → T-T-02 → T-T-03 + T-T-04 + T-T-05 + T-T-06 [parallel]
Phase 2: T-T-07 + T-T-08 [parallel] → T-T-09 + T-T-10 [parallel]
Phase 3: T-T-11 → T-T-12
```

## Quality Gates

- All tests pass with `pytest -v`
- Coverage >= 85% with `pytest --cov`
- No real external service connections in tests
- No real user data in test fixtures
- Async tests properly use pytest-asyncio
