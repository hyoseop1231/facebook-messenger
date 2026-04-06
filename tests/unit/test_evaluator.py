"""Unit tests for the CDP evaluator module."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest

from fb_messenger.cdp.evaluator import evaluate


class TestEvaluate:
    @pytest.mark.asyncio
    async def test_evaluate_success(self) -> None:
        mock_ws = AsyncMock()
        mock_ws.send = AsyncMock()
        mock_ws.recv = AsyncMock(
            return_value=json.dumps(
                {
                    "id": 1,
                    "result": {"result": {"type": "number", "value": 42}},
                }
            )
        )
        mid = [0]
        result = await evaluate(mock_ws, "21 * 2", mid)
        assert result == 42
        assert mid[0] == 1

    @pytest.mark.asyncio
    async def test_evaluate_increments_mid(self) -> None:
        mock_ws = AsyncMock()
        mock_ws.send = AsyncMock()
        mock_ws.recv = AsyncMock(
            return_value=json.dumps(
                {
                    "id": 2,
                    "result": {"result": {"type": "string", "value": "hello"}},
                }
            )
        )
        mid = [1]
        result = await evaluate(mock_ws, "'hello'", mid)
        assert result == "hello"
        assert mid[0] == 2

    @pytest.mark.asyncio
    async def test_evaluate_js_error(self) -> None:
        mock_ws = AsyncMock()
        mock_ws.send = AsyncMock()
        mock_ws.recv = AsyncMock(
            return_value=json.dumps(
                {
                    "id": 1,
                    "result": {"result": {"subtype": "error", "description": "ReferenceError: x is not defined"}},
                }
            )
        )
        mid = [0]
        result = await evaluate(mock_ws, "x", mid)
        assert isinstance(result, dict)
        assert "error" in result
        assert "ReferenceError" in result["error"]

    @pytest.mark.asyncio
    async def test_evaluate_skips_non_matching_ids(self) -> None:
        mock_ws = AsyncMock()
        mock_ws.send = AsyncMock()
        # First recv returns non-matching id, second returns matching
        mock_ws.recv = AsyncMock(
            side_effect=[
                json.dumps({"id": 99, "method": "event"}),
                json.dumps({"id": 1, "result": {"result": {"value": "done"}}}),
            ]
        )
        mid = [0]
        result = await evaluate(mock_ws, "test", mid)
        assert result == "done"
        assert mock_ws.recv.call_count == 2

    @pytest.mark.asyncio
    async def test_evaluate_sends_correct_cdp_message(self) -> None:
        mock_ws = AsyncMock()
        mock_ws.send = AsyncMock()
        mock_ws.recv = AsyncMock(
            return_value=json.dumps(
                {
                    "id": 1,
                    "result": {"result": {"value": None}},
                }
            )
        )
        mid = [0]
        await evaluate(mock_ws, "console.log('test')", mid, timeout=60)

        sent_data = json.loads(mock_ws.send.call_args[0][0])
        assert sent_data["method"] == "Runtime.evaluate"
        assert sent_data["params"]["expression"] == "console.log('test')"
        assert sent_data["params"]["timeout"] == 60000
        assert sent_data["params"]["returnByValue"] is True
        assert sent_data["params"]["awaitPromise"] is True
