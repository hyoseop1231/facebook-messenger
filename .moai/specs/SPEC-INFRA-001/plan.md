# SPEC-INFRA-001: Implementation Plan

## Phase 1: Security & Environment Management (T-I-01 ~ T-I-05)

### T-I-01: Create .env.example
- 모든 환경변수 목록 정의
- 기본값과 설명 포함
- python-dotenv 통합 (settings.py에서 사용)
- 변수 목록:
  - CHROME_DEBUG_PORT=18792
  - FB_USER_ID=
  - FB_PARTNER_ID=
  - FB_GRAPHQL_DOC_ID=
  - OUTPUT_DIR=./output
  - NEO4J_URI=
  - NEO4J_USER=
  - NEO4J_PASSWORD=
  - LOG_LEVEL=INFO
  - LOG_FORMAT=json

### T-I-02: Extend settings.py
- SPEC-REFACTOR-001에서 생성된 settings.py 확장
- 모든 민감 값을 환경변수로 분리
- Pydantic BaseSettings 또는 dataclass 기반
- 유효성 검사 (포트 범위, 필수 값 체크)

### T-I-03: Input validation module
- src/fb_messenger/validators.py 생성
- ZIP 파일 경로 검증 (path traversal 방지)
  - Path.resolve() + 기본 경로 내 포함 확인
- JSON 파일 스키마 검증
  - jsonschema 또는 Pydantic 기반
- 파일 크기 제한 검사

### T-I-04: Strengthen .gitignore
- .env 추가 (이미 .gitignore에 있을 수 있으나 확인)
- output/ 디렉토리 확인
- 자격 증명 파일 패턴 추가
  - *.pem, *.key, credentials.json
- 개인 데이터 패턴 추가
  - *_backup.json, merged_*.json

### T-I-05: Setup pre-commit hooks
- pre-commit 패키지 설치
- .pre-commit-config.yaml 생성
- hooks:
  - ruff (lint + format)
  - mypy (type check)
  - detect-secrets (민감 정보 감지)
  - check-added-large-files (100MB 제한)
  - no-commit-to-branch (main/master 직접 커밋 방지)

## Phase 2: CI/CD Pipeline (T-I-06 ~ T-I-08)

### T-I-06: GitHub Actions workflow
- .github/workflows/ci.yml 생성
- Trigger: push, pull_request
- Jobs:
  1. lint: ruff check + ruff format --check
  2. typecheck: mypy --strict
  3. test: pytest --cov --cov-fail-under=85
- Python 3.12+ matrix
- 캐싱: pip dependencies

### T-I-07: Coverage reporting
- pytest-cov 결과를 GitHub Actions에 표시
- coverage-comment-action 또는 codecov 연동
- PR에 커버리지 변화 코멘트

### T-I-08: Branch protection guide
- README에 권장 branch protection rules 문서화
- main 브랜치: CI 통과 필수, 리뷰 필수
- 설정 방법 가이드

## Phase 3: Docker & Operations (T-I-09 ~ T-I-12)

### T-I-09: Create Dockerfile
- Multi-stage build
  - Stage 1: 의존성 설치
  - Stage 2: 애플리케이션 복사
- Python 3.12-slim 기반
- 비특권 사용자로 실행
- Health check 포함
- 주의: Chrome CDP는 Docker 내에서 지원 안 됨
  - 파싱/병합/동기화만 Docker에서 실행

### T-I-10: Create docker-compose.yml
- Services:
  - app: fb-messenger 애플리케이션
  - neo4j: Neo4j 데이터베이스 (선택)
- Volumes:
  - output/: 출력 데이터 영속화
  - messenger_backup/: 백업 ZIP 마운트
- Networks: app-network
- Environment: .env 파일 로드

### T-I-11: Health check & status report
- 동기화 상태 리포트 기능
  - 마지막 동기화 시간
  - 총 메시지 수
  - Neo4j 연결 상태
- CLI 서브커맨드: `python -m fb_messenger status`

### T-I-12: Migrate periodic_sync.sh
- Docker cron 또는 Python APScheduler로 전환 검토
- .env 파일 로드 추가
- 새 패키지 구조 반영 (`python -m fb_messenger update`)
- 로그 로테이션 설정

## Execution Order

```
Phase 1: T-I-01 + T-I-02 [parallel] → T-I-03 → T-I-04 + T-I-05 [parallel]
Phase 2: T-I-06 → T-I-07 → T-I-08
Phase 3: T-I-09 + T-I-10 [parallel] → T-I-11 → T-I-12
```

## Quality Gates

- `.env.example` contains all required variables
- Zero secrets in Git history (`git log --all -p | grep -c "password"` = 0)
- pre-commit hooks block `.env` commits
- GitHub Actions CI passes on all branches
- Docker build completes without errors
- Docker container starts and reports healthy status
