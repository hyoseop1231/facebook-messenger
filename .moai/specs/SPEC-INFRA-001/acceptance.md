# SPEC-INFRA-001: Acceptance Criteria

## Scenario 1: Environment Variable Management

**Given** the .env system is implemented
**When** the application starts
**Then** all sensitive values are loaded from environment variables or .env file
**And** `.env.example` contains all required variables with descriptions
**And** the application fails gracefully with clear error when required variables are missing

## Scenario 2: Input Validation

**Given** the validator module is implemented
**When** a ZIP file path is provided
**Then** path traversal attempts (../ sequences) are detected and rejected
**And** only files within the allowed base directory are accepted
**And** a clear error message identifies the invalid path

## Scenario 3: Pre-commit Hooks

**Given** pre-commit hooks are configured
**When** a developer attempts to commit a .env file
**Then** the commit is blocked with a warning message
**And** ruff lint errors block the commit
**And** large files (>100MB) are blocked

## Scenario 4: CI/CD Pipeline

**Given** GitHub Actions workflow is configured
**When** a push event occurs on any branch
**Then** lint check (ruff) runs and reports results
**And** type check (mypy --strict) runs and reports results
**And** tests run with coverage report
**And** pipeline fails if coverage < 85%

## Scenario 5: Docker Build

**Given** Dockerfile and docker-compose.yml exist
**When** `docker compose up` is executed
**Then** the application container starts successfully
**And** Neo4j container is available (if configured)
**And** output volume is mounted and accessible
**And** the application runs as a non-root user

## Scenario 6: Docker Operations

**Given** the Docker container is running
**When** `docker compose exec app python -m fb_messenger parse --help` is executed
**Then** the CLI help is displayed
**And** backup ZIP files are accessible via volume mount
**And** parsed output is written to the mounted output directory

## Scenario 7: Gitignore Compliance

**Given** the strengthened .gitignore
**When** `git status` is run after generating output
**Then** .env files are not shown as untracked
**And** output/*.json files are not shown as untracked
**And** credential files (*.pem, *.key) are not shown as untracked

## Scenario 8: Status Report

**Given** the status command is implemented
**When** `python -m fb_messenger status` is executed
**Then** last sync timestamp is displayed
**And** total message count is displayed
**And** Neo4j connection status is shown (connected/disconnected)
**And** output directory size is reported

## Edge Cases

### Edge Case 1: Missing .env File
**Given** no .env file exists
**When** the application starts
**Then** environment variables from the system are used as fallback
**And** default values are applied where defined
**And** missing required values produce a clear startup error

### Edge Case 2: Docker Without Neo4j
**Given** docker-compose is started without Neo4j service
**When** sync is attempted
**Then** the application logs a warning about missing Neo4j
**And** local JSON operations continue normally
**And** no crash occurs

### Edge Case 3: CI/CD With No Tests
**Given** the CI pipeline runs on a branch with no test changes
**When** the pipeline executes
**Then** existing tests still run
**And** coverage threshold is still enforced
**And** lint and type checks run independently

## Performance Criteria

- Docker image build completes in <= 2 minutes
- Docker container startup time <= 5 seconds
- CI/CD pipeline completes in <= 5 minutes
- Pre-commit hooks execute in <= 10 seconds
