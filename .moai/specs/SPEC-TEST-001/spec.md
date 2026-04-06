---
id: SPEC-TEST-001
version: "1.0.0"
status: approved
created: "2026-02-09"
updated: "2026-02-09"
author: MoAI
priority: high
---

## HISTORY

| Date | Version | Change |
|------|---------|--------|
| 2026-02-09 | 1.0.0 | Initial SPEC creation |

---

# SPEC-TEST-001: Comprehensive Test Suite

## Overview

핵심 비즈니스 로직에 대한 단위 테스트, 통합 테스트, JSON 스키마 검증을 구현하여 85%+ 코드 커버리지를 달성한다.

### Background

현재 프로젝트의 테스트 커버리지는 0%이다. 발신자 감지, 메시지 정규화, 중복 제거 등 핵심 로직이 테스트 없이 운영되고 있어 리팩토링 시 회귀 버그 위험이 높다.

### Scope

- pytest 기반 테스트 인프라 구축
- 핵심 모듈 단위 테스트
- CDP/Neo4j mock 기반 통합 테스트
- JSON 스키마 유효성 검사
- 85%+ 커버리지 달성

### Out of Scope

- 실제 Chrome 브라우저를 사용하는 E2E 테스트
- 실제 Neo4j 인스턴스를 사용하는 통합 테스트
- 성능/부하 테스트

---

## Requirements

### Ubiquitous Requirements

- **REQ-T-001**: 시스템은 **항상** pytest를 사용하여 모든 테스트를 실행할 수 있어야 한다.
- **REQ-T-002**: 시스템은 **항상** 85% 이상의 코드 커버리지를 유지해야 한다.
- **REQ-T-003**: 시스템은 **항상** 테스트 실행 시 외부 서비스(Chrome, Neo4j)에 의존하지 않아야 한다.

### Event-Driven Requirements

- **REQ-T-004**: **WHEN** 발신자 감지 테스트가 실행되면 **THEN** aria-label, 버블 위치, 프로필 이미지 3가지 방식 모두에 대한 정확도가 검증되어야 한다.
- **REQ-T-005**: **WHEN** 메시지 정규화 테스트가 실행되면 **THEN** DYI, E2E, DOM 스크래핑 3가지 소스의 변환 결과가 동일한 통합 스키마를 따르는지 검증되어야 한다.
- **REQ-T-006**: **WHEN** 중복 제거 테스트가 실행되면 **THEN** 타임스탬프+텍스트 기반 중복 감지 정확도가 100%여야 한다.

### State-Driven Requirements

- **REQ-T-007**: **IF** Facebook DYI ZIP에 Latin-1 인코딩 문자열이 포함되어 있으면 **THEN** `fix_encoding()`이 올바른 UTF-8 문자열로 복원되는지 검증해야 한다.
- **REQ-T-008**: **IF** JSON 파일 스키마가 예상과 다르면 **THEN** 유효성 검사가 명확한 오류를 보고해야 한다.

### Unwanted Requirements

- **REQ-T-009**: 테스트는 실제 Chrome 브라우저나 Neo4j 인스턴스에 연결을 시도**하지 않아야 한다**.
- **REQ-T-010**: 테스트는 실제 사용자 데이터(개인 메시지 내용)를 포함**하지 않아야 한다** (익명화된 fixture 사용).

### Optional Requirements

- **REQ-T-011**: **가능하면** integration test로 실제 DYI ZIP 파일의 파싱 결과를 검증하는 테스트를 제공한다 (별도 마커로 분리).

---

## Test Priority Matrix

| Module | Priority | Reason |
|--------|----------|--------|
| sender.py | Critical | 비즈니스 핵심, 3가지 감지 전략 |
| normalizer.py | Critical | 3가지 소스 포맷 통합 정확성 |
| merger.py | High | 78K+ 메시지 데이터 무결성 |
| fix_encoding() | High | Facebook Latin-1 인코딩 문제 |
| backup_parser.py | Medium | 복잡한 ZIP 구조 처리 |
| cdp/client.py | Medium | 외부 서비스 의존성 mock |
| neo4j_sync.py | Low | 외부 시스템, mock 위주 |

## Risk Analysis

| Risk | Impact | Mitigation |
|------|--------|------------|
| 개인 데이터가 테스트에 노출 | High | 모든 fixture는 익명화된 가상 데이터 사용 |
| CDP mock이 실제 동작과 차이 | Medium | 실제 CDP 응답 구조를 기록하여 fixture 생성 |
| 85% 커버리지 목표 미달 | Low | JS 인라인 코드 제외 후 Python 코드 기준 측정 |

## Dependencies

- SPEC-REFACTOR-001 (패키지 구조 완성 필요)

## Blocks

- SPEC-INFRA-001 (CI/CD에 테스트 포함)
