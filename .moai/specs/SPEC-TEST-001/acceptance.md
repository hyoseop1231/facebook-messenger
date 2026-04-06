# SPEC-TEST-001: Acceptance Criteria

## Scenario 1: Test Execution

**Given** the test suite is complete
**When** `pytest -v` is executed from the project root
**Then** all tests pass with zero failures
**And** test output shows clear pass/fail status per test
**And** execution completes in under 30 seconds (excluding integration tests)

## Scenario 2: Code Coverage

**Given** all unit and integration tests are written
**When** `pytest --cov=src/fb_messenger --cov-report=term` is executed
**Then** overall coverage is >= 85%
**And** core modules (sender, normalizer, merger) have >= 90% coverage
**And** coverage report is generated in HTML format

## Scenario 3: Sender Detection Testing

**Given** the SenderDetector test suite exists
**When** sender detection tests are executed
**Then** all 3 detection strategies (aria-label, bubble position, profile image) are tested
**And** fallback chain behavior is verified
**And** Korean text patterns ("회원님이", "님의 답장") are correctly handled
**And** unknown sender returns "unknown"

## Scenario 4: Message Normalization Testing

**Given** the MessageNormalizer test suite exists
**When** normalization tests are executed
**Then** DYI format messages produce correct unified schema output
**And** E2E format messages produce correct unified schema output
**And** DOM scraping format messages produce correct unified schema output
**And** all 3 sources produce structurally identical output

## Scenario 5: Deduplication Accuracy

**Given** the MessageMerger test suite exists
**When** deduplication tests are executed with known duplicate data
**Then** 100% of duplicates are detected and removed
**And** zero false positives (non-duplicates incorrectly removed)
**And** message ordering is preserved after deduplication

## Scenario 6: Encoding Fix Verification

**Given** encoding test fixtures contain Latin-1 encoded Korean text
**When** fix_encoding() tests are executed
**Then** all Latin-1 encoded strings are correctly converted to UTF-8
**And** already valid UTF-8 strings are unchanged
**And** emoji characters are preserved correctly

## Scenario 7: No External Dependencies

**Given** the complete test suite
**When** tests are run in an isolated environment (no Chrome, no Neo4j)
**Then** all tests pass without external service connections
**And** CDP tests use AsyncMock for WebSocket communication
**And** Neo4j tests use GraphStore Protocol mock

## Scenario 8: Data Privacy

**Given** the test fixtures directory
**When** all fixture files are examined
**Then** zero real user messages are present
**And** all names are anonymized (e.g., "User A", "User B")
**And** all timestamps are synthetic
**And** no real Facebook user IDs are present

## Edge Cases

### Edge Case 1: Empty Message Text
**Given** a message with empty text content
**When** normalization is performed
**Then** the message is preserved with empty string text
**And** deduplication still works based on timestamp

### Edge Case 2: Duplicate Timestamps
**Given** two different messages with identical timestamps
**When** deduplication is performed
**Then** both messages are preserved (different text content)
**And** ordering is stable (deterministic)

### Edge Case 3: Unicode Edge Cases
**Given** messages containing unusual Unicode (CJK, combining marks, RTL)
**When** normalization and encoding fix are applied
**Then** all characters are preserved correctly
**And** no mojibake or corruption occurs

## Performance Criteria

- Unit test suite completes in <= 10 seconds
- Integration test suite completes in <= 30 seconds
- Memory usage during tests does not exceed 200MB
- Fixture loading completes in <= 1 second
