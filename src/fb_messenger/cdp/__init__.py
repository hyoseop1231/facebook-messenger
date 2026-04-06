"""Chrome DevTools Protocol (CDP) client for Messenger tab interaction.

Handles WebSocket connections, JavaScript evaluation, and page navigation
through Chrome's remote debugging interface.
"""

from fb_messenger.cdp.client import MessengerCDPClient
from fb_messenger.cdp.evaluator import evaluate
from fb_messenger.cdp.exceptions import (
    CDPConnectionError,
    CDPError,
    CDPEvaluationError,
    MessengerTabNotFoundError,
)

__all__ = [
    "CDPConnectionError",
    "CDPError",
    "CDPEvaluationError",
    "MessengerCDPClient",
    "MessengerTabNotFoundError",
    "evaluate",
]
