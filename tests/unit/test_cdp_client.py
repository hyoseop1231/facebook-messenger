"""Unit tests for MessengerCDPClient."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from fb_messenger.cdp.client import MessengerCDPClient
from fb_messenger.cdp.exceptions import (
    CDPConnectionError,
    CDPEvaluationError,
    MessengerTabNotFoundError,
)


@pytest.fixture
def client() -> MessengerCDPClient:
    with patch("fb_messenger.cdp.client.get_settings") as mock_gs:
        mock_gs.return_value.chrome.debug_port = 19222
        return MessengerCDPClient()


@pytest.fixture
def connected_client(client: MessengerCDPClient) -> MessengerCDPClient:
    """Client with a mock WebSocket already attached."""
    ws = AsyncMock()
    client.ws = ws
    client._msg_id = 0
    return client


class TestConnect:
    @pytest.mark.asyncio
    async def test_connect_success(self, client: MessengerCDPClient) -> None:
        tabs = [
            {"url": "https://www.messenger.com/t/123", "type": "page", "title": "Messenger", "webSocketDebuggerUrl": "ws://localhost:19222/devtools/page/ABC"},
        ]
        mock_ws = AsyncMock()

        async def fake_attempt_connect(attempt: int) -> MessengerCDPClient:
            client.ws = mock_ws
            client.ws_url = "ws://localhost:19222/devtools/page/ABC"
            return client

        with patch.object(client, "_attempt_connect", side_effect=fake_attempt_connect):
            result = await client.connect()
            assert result is client
            assert client.ws is not None

    @pytest.mark.asyncio
    async def test_connect_no_messenger_tab(self, client: MessengerCDPClient) -> None:
        with patch.object(client, "_attempt_connect", side_effect=MessengerTabNotFoundError("No tab")):
            with pytest.raises(MessengerTabNotFoundError):
                await client.connect()

    @pytest.mark.asyncio
    async def test_connect_chrome_unreachable(self, client: MessengerCDPClient) -> None:
        with (
            patch.object(client, "_attempt_connect", side_effect=ConnectionError("refused")),
            patch("asyncio.sleep", new_callable=AsyncMock),
        ):
            with pytest.raises(CDPConnectionError):
                await client.connect()

    @pytest.mark.asyncio
    async def test_connect_retries_then_fails(self, client: MessengerCDPClient) -> None:
        """Test that connect retries on transient errors."""
        call_count = 0

        async def failing_attempt(attempt: int) -> MessengerCDPClient:
            nonlocal call_count
            call_count += 1
            raise OSError("transient")

        with (
            patch.object(client, "_attempt_connect", side_effect=failing_attempt),
            patch("asyncio.sleep", new_callable=AsyncMock),
        ):
            with pytest.raises(CDPConnectionError):
                await client.connect()
            assert call_count == 3  # _MAX_CONNECT_RETRIES


class TestClose:
    @pytest.mark.asyncio
    async def test_close_connected(self, connected_client: MessengerCDPClient) -> None:
        await connected_client.close()
        assert connected_client.ws is None

    @pytest.mark.asyncio
    async def test_close_not_connected(self, client: MessengerCDPClient) -> None:
        await client.close()  # Should not raise


class TestSendCdp:
    @pytest.mark.asyncio
    async def test_send_cdp_success(self, connected_client: MessengerCDPClient) -> None:
        response = {"id": 1, "result": {"value": 42}}
        connected_client.ws.recv = AsyncMock(return_value=json.dumps(response))

        result = await connected_client._send_cdp("Runtime.evaluate", {"expression": "1+1"})
        assert result["id"] == 1
        connected_client.ws.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_cdp_not_connected(self, client: MessengerCDPClient) -> None:
        with pytest.raises(CDPConnectionError):
            await client._send_cdp("Runtime.evaluate")

    @pytest.mark.asyncio
    async def test_send_cdp_skips_events(self, connected_client: MessengerCDPClient) -> None:
        """Events (no 'id') should be skipped until the matching response."""
        event = json.dumps({"method": "Network.requestWillBeSent", "params": {}})
        response = json.dumps({"id": 1, "result": {}})
        connected_client.ws.recv = AsyncMock(side_effect=[event, response])

        result = await connected_client._send_cdp("Page.enable")
        assert result["id"] == 1


class TestEvaluate:
    @pytest.mark.asyncio
    async def test_evaluate_success(self, connected_client: MessengerCDPClient) -> None:
        response = {"id": 1, "result": {"result": {"value": "hello"}}}
        connected_client.ws.recv = AsyncMock(return_value=json.dumps(response))

        val = await connected_client.evaluate("'hello'")
        assert val == "hello"

    @pytest.mark.asyncio
    async def test_evaluate_cdp_error(self, connected_client: MessengerCDPClient) -> None:
        response = {"id": 1, "error": {"message": "fail"}}
        connected_client.ws.recv = AsyncMock(return_value=json.dumps(response))

        with pytest.raises(CDPEvaluationError):
            await connected_client.evaluate("bad()")

    @pytest.mark.asyncio
    async def test_evaluate_js_error(self, connected_client: MessengerCDPClient) -> None:
        response = {
            "id": 1,
            "result": {"result": {"subtype": "error", "description": "ReferenceError: x is not defined"}},
        }
        connected_client.ws.recv = AsyncMock(return_value=json.dumps(response))

        with pytest.raises(CDPEvaluationError, match="ReferenceError"):
            await connected_client.evaluate("x")


class TestGetCookies:
    @pytest.mark.asyncio
    async def test_get_cookies(self, connected_client: MessengerCDPClient) -> None:
        response = {"id": 1, "result": {"cookies": [{"name": "c_user", "value": "123"}]}}
        connected_client.ws.recv = AsyncMock(return_value=json.dumps(response))

        cookies = await connected_client.get_cookies()
        assert len(cookies) == 1
        assert cookies[0]["name"] == "c_user"


class TestGetDtsgToken:
    @pytest.mark.asyncio
    async def test_get_dtsg(self, connected_client: MessengerCDPClient) -> None:
        response = {"id": 1, "result": {"result": {"value": "AQtoken123"}}}
        connected_client.ws.recv = AsyncMock(return_value=json.dumps(response))

        token = await connected_client.get_dtsg_token()
        assert token == "AQtoken123"


class TestContextManager:
    @pytest.mark.asyncio
    async def test_async_context_manager(self, client: MessengerCDPClient) -> None:
        client.connect = AsyncMock(return_value=client)
        client.close = AsyncMock()

        async with client as c:
            assert c is client
        client.close.assert_called_once()
