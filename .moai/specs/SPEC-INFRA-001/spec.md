---
id: SPEC-INFRA-001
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

# SPEC-INFRA-001: Security & Infrastructure

## Overview

보안 강화, 환경 관리, CI/CD 파이프라인, Docker 컨테이너화를 수행하여 프로덕션 수준의 인프라를 구축한다.

### Background

현재 프로젝트는 CI/CD가 없고, 민감 설정이 코드에 하드코딩되어 있으며, Docker 지원이 없다. 78,000+ 개인 메시지가 평문 JSON으로 저장되어 있어 보안 위험이 존재한다.

### Scope

- .env 기반 환경변수 관리
- 입력 유효성 검사 (path traversal 방지)
- GitHub Actions CI/CD 파이프라인
- Docker + docker-compose 구성
- pre-commit hook 설정

### Out of Scope

- 데이터 암호화 (별도 SPEC으로 분리 가능)
- 모니터링/알림 시스템 (별도 SPEC)
- Kubernetes 배포

---

## Requirements

### Ubiquitous Requirements

- **REQ-I-001**: 시스템은 **항상** 민감한 설정값을 환경변수 또는 `.env` 파일에서 로드해야 한다.
- **REQ-I-002**: 시스템은 **항상** structured logging을 사용하여 JSON 포맷의 로그를 출력해야 한다.
- **REQ-I-003**: 시스템은 **항상** 입력 파일 경로에 대한 유효성 검사를 수행해야 한다.

### Event-Driven Requirements

- **REQ-I-004**: **WHEN** Git에 push 이벤트가 발생하면 **THEN** GitHub Actions가 lint, type check, 테스트를 자동 실행해야 한다.
- **REQ-I-005**: **WHEN** main 브랜치에 merge되면 **THEN** Docker 이미지가 자동 빌드되어야 한다.
- **REQ-I-006**: **WHEN** `.env` 파일이 Git staging에 추가되면 **THEN** pre-commit hook이 이를 차단해야 한다.

### State-Driven Requirements

- **REQ-I-007**: **IF** Docker 컨테이너 내에서 실행 중이면 **THEN** 시스템은 환경변수에서 모든 설정을 로드하고 볼륨 마운트된 경로를 사용해야 한다.
- **REQ-I-008**: **IF** 출력 JSON 파일 크기가 100MB를 초과하면 **THEN** 시스템은 gzip 압축을 적용해야 한다.

### Unwanted Requirements

- **REQ-I-009**: 시스템은 `.env` 파일, 개인 사용자 ID, Neo4j 자격 증명을 Git 저장소에 커밋**하지 않아야 한다**.
- **REQ-I-010**: 시스템은 출력 JSON 파일에 사용자의 Facebook 쿠키 또는 인증 토큰을 저장**하지 않아야 한다**.

### Optional Requirements

- **REQ-I-011**: **가능하면** Prometheus/StatsD 호환 메트릭 수집을 제공한다.
- **REQ-I-012**: **가능하면** 동기화 실패 시 Slack/Discord webhook 알림을 전송한다.

---

## Risk Analysis

| Risk | Impact | Mitigation |
|------|--------|------------|
| CDP는 Docker 내부에서 Chrome 접근 불가 | High | CDP 추출은 호스트 실행, Docker는 파싱/동기화 전용 |
| .env 전환 시 기존 cron job 중단 | Medium | .env.example + 마이그레이션 스크립트 제공 |
| CI/CD에서 개인 데이터 접근 필요 | Low | 테스트는 mock 데이터 전용, CI에 개인 데이터 불필요 |

## Dependencies

- SPEC-REFACTOR-001 (패키지 구조 필수)
- SPEC-TEST-001 (CI/CD에 테스트 포함)

## Blocks

- 없음 (최종 SPEC)
