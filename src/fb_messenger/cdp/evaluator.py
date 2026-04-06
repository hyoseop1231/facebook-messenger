"""Standalone CDP evaluator for raw WebSocket usage.

Provides a lightweight evaluate() function that mirrors the pattern used
in extract_recent.py and update.py for scripts that communicate directly
with a Chrome tab via a WebSocket connection rather than through the
full MessengerCDPClient class.

Migrated from: extract_recent.py evaluate(), update.py cdp_eval()
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from fb_messenger.logging_config import get_logger

if TYPE_CHECKING:
    import websockets.asyncio.client

logger = get_logger(__name__)

# Default timeout for JS evaluation in seconds
_DEFAULT_TIMEOUT_SECONDS: int = 120


async def evaluate(
    ws: websockets.asyncio.client.ClientConnection,
    expression: str,
    mid_holder: list[int],
    timeout: int = _DEFAULT_TIMEOUT_SECONDS,
) -> Any:
    """Evaluate a JavaScript expression via a raw CDP WebSocket.

    This function sends a Runtime.evaluate CDP command through the
    provided WebSocket connection and waits for the matching response.
    It uses a mutable list as a message-ID counter to maintain state
    across calls without requiring a class instance.

    Args:
        ws: An open websockets ClientConnection to a Chrome debug tab.
        expression: JavaScript code to evaluate in the page context.
        mid_holder: A single-element list ``[int]`` used as a mutable
            counter for CDP message IDs. Incremented on each call.
        timeout: Maximum wait time in seconds (default: 120).

    Returns:
        The JavaScript return value deserialized from the CDP response.
        Returns a dict with an ``"error"`` key if the JS execution
        produced an error, preserving the original error-handling
        behavior from the legacy scripts.
    """
    mid_holder[0] += 1
    mid: int = mid_holder[0]

    message: dict[str, Any] = {
        "id": mid,
        "method": "Runtime.evaluate",
        "params": {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": True,
            "timeout": timeout * 1000,
        },
    }

    await ws.send(json.dumps(message))

    while True:
        raw: str | bytes = await ws.recv()
        resp: dict[str, Any] = json.loads(raw)
        if resp.get("id") == mid:
            res: dict[str, Any] = resp.get("result", {}).get("result", {})
            if res.get("subtype") == "error":
                description = res.get("description", "")
                logger.warning(
                    "cdp_eval_js_error",
                    description=description,
                    expression_preview=expression[:200],
                )
                return {"error": description}
            return res.get("value")
