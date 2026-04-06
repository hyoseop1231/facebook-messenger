# SPEC-REFACTOR-001: Acceptance Criteria

## Scenario 1: Package Structure Validation

**Given** the refactoring is complete
**When** a developer examines the project structure
**Then** all Python source code is under `src/fb_messenger/`
**And** `pyproject.toml` defines all dependencies and build settings
**And** the project can be installed with `pip install -e .`
**And** no Python source files exist at the root level (except scripts/)

## Scenario 2: CDP Extraction Equivalence

**Given** the CDPExtractor is implemented with Strategy Pattern
**When** a full extraction is performed with the new system
**Then** the output JSON contains the same messages as the legacy `extract_recent.py` output
**And** sender detection accuracy is equal to or better than the legacy scripts
**And** media URLs are correctly extracted
**And** timestamp normalization produces identical results

## Scenario 3: Backup Parsing Equivalence

**Given** the BackupParser is refactored
**When** the same DYI ZIP files are parsed
**Then** the output matches the legacy `parse_backup.py` output exactly
**And** Latin-1 encoding fix produces correct UTF-8 strings
**And** all 78,631 messages are preserved with identical content

## Scenario 4: Merge & Deduplication Equivalence

**Given** the MessageMerger is implemented
**When** backup data and scraped data are merged
**Then** deduplication produces the same result count as legacy merge
**And** no data loss occurs (message count >= legacy count)
**And** timestamp ordering is maintained

## Scenario 5: Neo4j Sync Independence

**Given** the GraphStore interface is defined
**When** Neo4j sync is executed
**Then** no import from `~/Development/Kitech_mail/` exists in the codebase
**And** Neo4j connection uses environment variables from `.env`
**And** sync produces the same graph structure as the legacy script

## Scenario 6: Configuration System

**Given** the settings system is implemented
**When** all hardcoded values are examined
**Then** zero absolute paths exist in Python source code
**And** all configurable values are loaded from environment variables or `.env`
**And** `.env.example` contains all required variables with descriptions
**And** default values allow the system to run without `.env` in development mode

## Scenario 7: Structured Logging

**Given** structured logging is configured
**When** any script is executed
**Then** zero `print()` calls exist in the codebase
**And** all output uses structlog with appropriate log levels
**And** JSON format logs are produced when LOG_FORMAT=json

## Scenario 8: Type Safety

**Given** type hints are added throughout
**When** `mypy --strict` is executed
**Then** zero type errors are reported
**And** all function signatures have complete type annotations
**And** all data models use Pydantic or dataclass with type definitions

## Scenario 9: CLI Interface

**Given** the CLI is implemented
**When** `python -m fb_messenger --help` is executed
**Then** all subcommands (extract, parse, merge, sync, update) are listed
**And** each subcommand accepts appropriate arguments
**And** `python -m fb_messenger update` performs the full pipeline

## Edge Cases

### Edge Case 1: Chrome Not Running
**Given** Chrome is not running with remote debugging
**When** CDP extraction is attempted
**Then** a clear error message with recovery instructions is displayed
**And** the system exits gracefully with a non-zero exit code

### Edge Case 2: Neo4j Not Configured
**Given** Neo4j connection details are not in `.env`
**When** sync is attempted
**Then** the system logs a warning and skips Neo4j sync
**And** local JSON output is still produced

### Edge Case 3: Empty or Corrupt ZIP
**Given** a DYI backup ZIP is corrupt or empty
**When** parsing is attempted
**Then** the system reports the error with the specific file path
**And** continues processing other valid ZIPs

## Performance Criteria

- Full extraction pipeline completes in <= 30 minutes for 78K messages
- Merge operation completes in <= 10 seconds for 78K messages
- Memory usage does not exceed 500MB during extraction
- Neo4j sync completes in <= 5 minutes for full dataset
