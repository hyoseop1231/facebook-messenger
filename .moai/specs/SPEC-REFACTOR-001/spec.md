---
id: SPEC-REFACTOR-001
version: "1.0.0"
status: approved
created: "2026-02-09"
updated: "2026-02-09"
author: MoAI
priority: critical
---

## HISTORY

| Date | Version | Change |
|------|---------|--------|
| 2026-02-09 | 1.0.0 | Initial SPEC creation |

---

# SPEC-REFACTOR-001: Core Architecture Refactoring

## Overview

6개 중복 추출 스크립트를 Strategy Pattern으로 통합하고, 패키지 구조를 수립하며, 외부 의존성을 분리하는 핵심 아키텍처 리팩토링.

### Background

현재 facebook-messenger 프로젝트는 11개 Python 파일(~3,500 LOC)로 구성된 스크립트 모음이다. 핵심 문제는 CDP 기반 추출 로직이 6개 파일에 중복 구현되어 있으며, 타입 힌트 없음, 하드코딩된 경로, print() 기반 로깅, ~/Development/Kitech_mail/에 대한 외부 의존성이 존재한다.

### Scope

- Python 소스 파일 전체 리팩토링
- src/fb_messenger/ 패키지 구조 수립
- 레거시 스크립트 제거

### Out of Scope

- 테스트 작성 (SPEC-TEST-001)
- CI/CD 파이프라인 (SPEC-INFRA-001)
- 데이터 마이그레이션 (기존 JSON 포맷 유지)

---

## Requirements

### Ubiquitous Requirements

- **REQ-R-001**: 시스템은 **항상** 모든 Python 모듈에 type hints를 포함해야 한다.
- **REQ-R-002**: 시스템은 **항상** `logging` 모듈을 사용한 structured logging으로 출력해야 한다 (print() 사용 금지).
- **REQ-R-003**: 시스템은 **항상** 설정값을 외부 설정 파일 또는 환경변수에서 로드해야 한다 (hardcoded 경로 금지).

### Event-Driven Requirements

- **REQ-R-004**: **WHEN** 사용자가 CDP 추출을 요청하면 **THEN** 통합된 `CDPExtractor`가 Strategy Pattern에 따라 적절한 추출 전략을 선택하여 실행해야 한다.
- **REQ-R-005**: **WHEN** 사용자가 DYI 백업 파싱을 요청하면 **THEN** `BackupParser`가 DYI ZIP과 E2E ZIP을 모두 처리하여 정규화된 메시지 형식을 반환해야 한다.
- **REQ-R-006**: **WHEN** 추출이 완료되면 **THEN** `MessageMerger`가 기존 데이터와 신규 데이터를 자동으로 병합하고 중복을 제거해야 한다.

### State-Driven Requirements

- **REQ-R-007**: **IF** Chrome 디버그 포트에 연결할 수 없는 상태이면 **THEN** 시스템은 명확한 오류 메시지와 복구 가이드를 제공해야 한다.
- **REQ-R-008**: **IF** Neo4j 연결 설정이 없는 상태이면 **THEN** 시스템은 Neo4j 동기화를 건너뛰고 로컬 JSON 저장만 수행해야 한다.

### Unwanted Requirements

- **REQ-R-009**: 시스템은 `~/Development/Kitech_mail/`에 대한 직접 경로 참조를 **하지 않아야 한다**. Neo4j 관련 클래스는 프로젝트 내부에 인터페이스로 분리되어야 한다.
- **REQ-R-010**: 시스템은 절대 경로를 소스 코드에 hardcoding **하지 않아야 한다**.

### Optional Requirements

- **REQ-R-011**: **가능하면** CLI 인터페이스(argparse 또는 click)를 제공하여 추출 모드, 대상 thread, 출력 경로 등을 파라미터로 지정할 수 있도록 한다.

---

## Target Architecture

```
facebook-messenger/
  pyproject.toml
  .env.example
  src/
    fb_messenger/
      __init__.py
      __main__.py           # CLI entry point
      settings.py            # 설정 관리 (환경변수 기반)
      logging_config.py      # Structured logging
      cdp/
        __init__.py
        client.py            # 통합 CDP 클라이언트
        evaluator.py          # JS evaluation 헬퍼
      extractors/
        __init__.py
        base.py              # Extractor Protocol
        cdp_extractor.py     # DOM 스크래핑 기반 추출
        backup_parser.py     # DYI/E2E ZIP 파싱
      processing/
        __init__.py
        normalizer.py        # 메시지 정규화
        merger.py             # 데이터 병합 + 중복 제거
        sender.py             # 발신자 감지
      sync/
        __init__.py
        graph_store.py        # GraphStore Protocol
        neo4j_sync.py         # Neo4j 동기화
      models/
        __init__.py
        message.py            # 메시지 데이터 모델
        thread.py             # Thread 데이터 모델
        media.py              # 미디어 데이터 모델
  scripts/
    periodic_sync.sh
```

## Technical Stack

| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.12+ | Runtime |
| pydantic | >= 2.9 | Settings, data models |
| structlog | >= 24.0 | Structured logging |
| click or typer | >= 8.1 / >= 0.12 | CLI framework |
| ruff | >= 0.8 | Linter + Formatter |
| mypy | >= 1.13 | Type checking |

## Risk Analysis

| Risk | Impact | Mitigation |
|------|--------|------------|
| CDP JavaScript 코드 변경 시 기능 손실 | High | 현재 동작하는 JS 코드를 그대로 보존, Python 래퍼만 리팩토링 |
| Kitech_mail 분리 시 Neo4j 기능 일시 중단 | Medium | GraphStore 인터페이스 + 어댑터 패턴으로 점진적 분리 |
| 데이터 포맷 변경 시 기존 JSON 호환성 문제 | Medium | 기존 JSON 스키마를 유지, 마이그레이션 유틸리티 제공 |

## Dependencies

- 없음 (최우선 실행 SPEC)

## Blocked By

- 없음

## Blocks

- SPEC-TEST-001
- SPEC-INFRA-001
