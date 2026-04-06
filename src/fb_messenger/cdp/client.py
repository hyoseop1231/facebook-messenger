"""Chrome DevTools Protocol client for Messenger tab interaction.

Provides an async context manager for connecting to a Chrome instance
via its remote debugging port, finding the Messenger tab, and executing
JavaScript expressions through the CDP Runtime.evaluate endpoint.

Migrated from: cdp_client.py (project root)
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import aiohttp
import websockets
import websockets.asyncio.client

from fb_messenger.cdp.exceptions import (
    CDPConnectionError,
    CDPEvaluationError,
    MessengerTabNotFoundError,
)
from fb_messenger.logging_config import get_logger
from fb_messenger.settings import get_settings

logger = get_logger(__name__)

# Maximum WebSocket frame size: 100 MB
_MAX_WS_SIZE: int = 100 * 1024 * 1024

# Retry configuration for connect()
_MAX_CONNECT_RETRIES: int = 3
_INITIAL_BACKOFF_SECONDS: float = 1.0


class MessengerCDPClient:
    """CDP-based Messenger client with async context manager support.

    Connects to a locally running Chrome instance via its remote debugging
    port, discovers the Messenger tab, and provides methods for JavaScript
    evaluation, page navigation, and token/cookie retrieval.

    Usage::

        async with MessengerCDPClient() as client:
            dtsg = await client.get_dtsg_token()
            result = await client.evaluate("document.title")
    """

    def __init__(self, debug_port: int | None = None) -> None:
        settings = get_settings()
        self.debug_port: int = debug_port if debug_port is not None else settings.chrome.debug_port
        self.debug_url: str = f"http://localhost:{self.debug_port}"
        self.ws: websockets.asyncio.client.ClientConnection | None = None
        self.ws_url: str | None = None
        self._msg_id: int = 0

    async def __aenter__(self) -> MessengerCDPClient:
        """Connect to the Messenger tab when entering the async context."""
        await self.connect()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        """Close the WebSocket connection when exiting the async context."""
        await self.close()

    async def connect(self) -> MessengerCDPClient:
        """Connect to the Messenger tab in Chrome with exponential backoff retry.

        Queries the Chrome debug endpoint for available tabs, finds the
        first tab whose URL contains 'messenger.com' and whose type is
        'page', then opens a WebSocket connection to that tab.

        Returns:
            self, to allow method chaining.

        Raises:
            CDPConnectionError: If connection fails after all retries.
            MessengerTabNotFoundError: If no Messenger tab is found.
        """
        last_error: Exception | None = None
        backoff = _INITIAL_BACKOFF_SECONDS

        for attempt in range(1, _MAX_CONNECT_RETRIES + 1):
            try:
                return await self._attempt_connect(attempt)
            except MessengerTabNotFoundError:
                # Do not retry if the tab simply does not exist
                raise
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "cdp_connect_retry",
                    attempt=attempt,
                    max_retries=_MAX_CONNECT_RETRIES,
                    error=str(exc),
                    backoff_seconds=backoff,
                )
                if attempt < _MAX_CONNECT_RETRIES:
                    await asyncio.sleep(backoff)
                    backoff *= 2

        msg = f"Failed to connect after {_MAX_CONNECT_RETRIES} attempts"
        raise CDPConnectionError(msg) from last_error

    async def _attempt_connect(self, attempt: int) -> MessengerCDPClient:
        """Single connection attempt to the Messenger tab.

        Args:
            attempt: Current attempt number for logging.

        Returns:
            self on success.

        Raises:
            MessengerTabNotFoundError: If no Messenger tab exists.
            CDPConnectionError: On HTTP or WebSocket errors.
        """
        try:
            async with aiohttp.ClientSession() as session, session.get(f"{self.debug_url}/json") as resp:
                tabs: list[dict[str, Any]] = await resp.json()
        except Exception as exc:
            msg = f"Cannot reach Chrome debug endpoint at {self.debug_url}: {exc}"
            raise CDPConnectionError(msg) from exc

        # Find the messenger.com tab
        target_tab: dict[str, Any] | None = None
        for tab in tabs:
            url = tab.get("url", "")
            if "messenger.com" in url and tab.get("type") == "page":
                target_tab = tab
                break

        if not target_tab:
            raise MessengerTabNotFoundError(
                f"No Messenger tab found. Open messenger.com in Chrome with --remote-debugging-port={self.debug_port}."
            )

        ws_url = target_tab.get("webSocketDebuggerUrl", "")
        if not ws_url:
            raise CDPConnectionError("Messenger tab has no webSocketDebuggerUrl.")

        try:
            self.ws_url = ws_url
            self.ws = await websockets.connect(
                ws_url,
                max_size=_MAX_WS_SIZE,
            )
        except Exception as exc:
            msg = f"WebSocket connection failed to {ws_url}: {exc}"
            raise CDPConnectionError(msg) from exc

        logger.info(
            "cdp_connected",
            title=target_tab.get("title", ""),
            url=target_tab.get("url", ""),
            attempt=attempt,
        )
        return self

    async def close(self) -> None:
        """Close the WebSocket connection if open."""
        if self.ws:
            try:
                await self.ws.close()
            except Exception as exc:
                logger.warning("cdp_close_error", error=str(exc))
            finally:
                self.ws = None
                logger.debug("cdp_connection_closed")

    async def reconnect(self) -> None:
        """Reconnect to the Messenger tab after navigation.

        Closes the existing connection, waits briefly for the page to
        stabilize, then re-establishes the connection.
        """
        await self.close()
        await asyncio.sleep(2)
        await self.connect()

    async def _send_cdp(
        self,
        method: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send a raw CDP command and wait for its response.

        Args:
            method: CDP method name (e.g. "Runtime.evaluate").
            params: Optional parameters dict for the CDP method.

        Returns:
            The full CDP response dict.

        Raises:
            CDPConnectionError: If the WebSocket is not connected.
        """
        if not self.ws:
            raise CDPConnectionError("WebSocket is not connected. Call connect() first.")

        self._msg_id += 1
        msg_id = self._msg_id
        msg: dict[str, Any] = {"id": msg_id, "method": method}
        if params:
            msg["params"] = params

        await self.ws.send(json.dumps(msg))

        while True:
            response: dict[str, Any] = json.loads(await self.ws.recv())
            if response.get("id") == msg_id:
                return response

    async def evaluate(self, expression: str, timeout: int = 30) -> Any:
        """Execute a JavaScript expression in the Messenger tab.

        Args:
            expression: JavaScript code to evaluate.
            timeout: Maximum wait time in seconds for the expression.

        Returns:
            The JavaScript return value (deserialized).

        Raises:
            CDPEvaluationError: If the CDP call or JS execution fails.
        """
        result = await self._send_cdp(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": True,
                "timeout": timeout * 1000,
            },
        )

        if "error" in result:
            raise CDPEvaluationError(
                f"CDP error: {result['error']}",
                expression=expression,
            )

        res: dict[str, Any] = result.get("result", {}).get("result", {})
        if res.get("subtype") == "error":
            description = res.get("description", "Unknown JS error")
            raise CDPEvaluationError(
                f"JS error: {description}",
                expression=expression,
            )

        return res.get("value")

    async def navigate(self, url: str) -> None:
        """Navigate the Messenger tab to a new URL and wait for load.

        After triggering navigation, reconnects the WebSocket and polls
        document.readyState until 'complete' or a maximum of 10 attempts.

        Args:
            url: The target URL to navigate to.
        """
        logger.info("cdp_navigating", url=url)
        await self.evaluate(f"window.location.href = '{url}'")
        await asyncio.sleep(3)
        await self.reconnect()

        # Wait for page load completion
        for _ in range(10):
            state = await self.evaluate("document.readyState")
            if state == "complete":
                logger.debug("cdp_navigation_complete", url=url)
                break
            await asyncio.sleep(1)

    async def get_dtsg_token(self) -> Any:
        """Retrieve the fb_dtsg CSRF token from the Messenger page.

        Returns:
            The DTSG token string, or None if unavailable.
        """
        return await self.evaluate(
            """
            (() => {
                try { return require('DTSGInitData').token; } catch(e) { return null; }
            })()
            """
        )

    async def get_user_info(self) -> Any:
        """Retrieve current user information from the Messenger page.

        Returns:
            A dict of user data from CurrentUserInitialData, or None.
        """
        return await self.evaluate(
            """
            (() => {
                try { return require('CurrentUserInitialData'); } catch(e) { return null; }
            })()
            """
        )

    async def get_cookies(self) -> list[dict[str, Any]]:
        """Retrieve browser cookies for Messenger and Facebook domains.

        Returns:
            A list of cookie dicts from the Network.getCookies CDP call.
        """
        result = await self._send_cdp(
            "Network.getCookies",
            {"urls": ["https://www.messenger.com", "https://www.facebook.com"]},
        )
        cookies: list[dict[str, Any]] = result.get("result", {}).get("cookies", [])
        return cookies
