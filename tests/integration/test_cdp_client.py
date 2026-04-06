"""Integration tests for CDP client with mocked connections."""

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
def mock_tabs() -> list[dict[str, Any]]:
    return [
        {
            "url": "https://www.messenger.com/t/12345",
            "title": "Messenger",
            "type": "page",
            "webSocketDebuggerUrl": "ws://localhost:18792/devtools/page/ABC123",
        },
    ]


class TestMessengerCDPClient:
    @patch("fb_messenger.cdp.client.get_settings")
    def test_init_default_port(self, mock_get_settings: MagicMock) -> None:
        mock_settings = MagicMock()
        mock_settings.chrome.debug_port = 18792
        mock_get_settings.return_value = mock_settings

        client = MessengerCDPClient()
        assert client.debug_port == 18792
        assert "18792" in client.debug_url

    @patch("fb_messenger.cdp.client.get_settings")
    def test_init_custom_port(self, mock_get_settings: MagicMock) -> None:
        mock_settings = MagicMock()
        mock_settings.chrome.debug_port = 9222
        mock_get_settings.return_value = mock_settings

        client = MessengerCDPClient(debug_port=9999)
        assert client.debug_port == 9999

    @pytest.mark.asyncio
    @patch("fb_messenger.cdp.client.get_settings")
    @patch("fb_messenger.cdp.client.websockets.connect", new_callable=AsyncMock)
    @patch("fb_messenger.cdp.client.aiohttp.ClientSession")
    async def test_connect_success(
        self,
        mock_session_cls: MagicMock,
        mock_ws_connect: AsyncMock,
        mock_get_settings: MagicMock,
        mock_tabs: list[dict[str, Any]],
    ) -> None:
        mock_settings = MagicMock()
        mock_settings.chrome.debug_port = 18792
        mock_get_settings.return_value = mock_settings

        # Mock aiohttp response
        mock_resp = AsyncMock()
        mock_resp.json = AsyncMock(return_value=mock_tabs)
        mock_session = AsyncMock()
        mock_session.get = MagicMock(
            return_value=AsyncMock(__aenter__=AsyncMock(return_value=mock_resp), __aexit__=AsyncMock())
        )
        mock_session_cls.return_value = AsyncMock(
            __aenter__=AsyncMock(return_value=mock_session), __aexit__=AsyncMock()
        )

        # Mock websocket - AsyncMock so await websockets.connect(...) works
        mock_ws = AsyncMock()
        mock_ws_connect.return_value = mock_ws

        client = MessengerCDPClient()
        await client.connect()
        assert client.ws is not None

    @pytest.mark.asyncio
    @patch("fb_messenger.cdp.client.get_settings")
    @patch("fb_messenger.cdp.client.aiohttp.ClientSession")
    async def test_connect_no_messenger_tab(
        self,
        mock_session_cls: MagicMock,
        mock_get_settings: MagicMock,
    ) -> None:
        mock_settings = MagicMock()
        mock_settings.chrome.debug_port = 18792
        mock_get_settings.return_value = mock_settings

        mock_resp = AsyncMock()
        mock_resp.json = AsyncMock(
            return_value=[
                {"url": "https://google.com", "type": "page", "webSocketDebuggerUrl": "ws://x"},
            ]
        )
        mock_session = AsyncMock()
        mock_session.get = MagicMock(
            return_value=AsyncMock(__aenter__=AsyncMock(return_value=mock_resp), __aexit__=AsyncMock())
        )
        mock_session_cls.return_value = AsyncMock(
            __aenter__=AsyncMock(return_value=mock_session), __aexit__=AsyncMock()
        )

        client = MessengerCDPClient()
        with pytest.raises(MessengerTabNotFoundError):
            await client.connect()

    @pytest.mark.asyncio
    @patch("fb_messenger.cdp.client.get_settings")
    async def test_evaluate_not_connected(self, mock_get_settings: MagicMock) -> None:
        mock_settings = MagicMock()
        mock_settings.chrome.debug_port = 18792
        mock_get_settings.return_value = mock_settings

        client = MessengerCDPClient()
        with pytest.raises(CDPConnectionError, match="not connected"):
            await client.evaluate("1+1")

    @pytest.mark.asyncio
    @patch("fb_messenger.cdp.client.get_settings")
    async def test_evaluate_success(self, mock_get_settings: MagicMock) -> None:
        mock_settings = MagicMock()
        mock_settings.chrome.debug_port = 18792
        mock_get_settings.return_value = mock_settings

        client = MessengerCDPClient()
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
        client.ws = mock_ws
        client._msg_id = 0

        result = await client.evaluate("21 * 2")
        assert result == 42

    @pytest.mark.asyncio
    @patch("fb_messenger.cdp.client.get_settings")
    async def test_evaluate_js_error(self, mock_get_settings: MagicMock) -> None:
        mock_settings = MagicMock()
        mock_settings.chrome.debug_port = 18792
        mock_get_settings.return_value = mock_settings

        client = MessengerCDPClient()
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
        client.ws = mock_ws
        client._msg_id = 0

        with pytest.raises(CDPEvaluationError, match="JS error"):
            await client.evaluate("x")

    @pytest.mark.asyncio
    @patch("fb_messenger.cdp.client.get_settings")
    async def test_close(self, mock_get_settings: MagicMock) -> None:
        mock_settings = MagicMock()
        mock_settings.chrome.debug_port = 18792
        mock_get_settings.return_value = mock_settings

        client = MessengerCDPClient()
        mock_ws = AsyncMock()
        client.ws = mock_ws
        await client.close()
        assert client.ws is None
        mock_ws.close.assert_called_once()
