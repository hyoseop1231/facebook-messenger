"""Custom exceptions for CDP client operations.

Defines specific error types for connection failures, JavaScript evaluation
errors, and Messenger tab discovery issues.
"""

from __future__ import annotations


class CDPError(Exception):
    """Base exception for all CDP-related errors."""


class CDPConnectionError(CDPError):
    """Raised when the CDP WebSocket connection cannot be established.

    This includes failures to reach the Chrome debug endpoint, WebSocket
    handshake errors, and unexpected disconnections during reconnection.
    """


class CDPEvaluationError(CDPError):
    """Raised when a CDP Runtime.evaluate call fails.

    This covers both CDP-level errors (protocol errors) and JavaScript
    runtime errors (thrown exceptions, syntax errors).
    """

    def __init__(self, message: str, expression: str = "") -> None:
        self.expression = expression
        super().__init__(message)


class MessengerTabNotFoundError(CDPError):
    """Raised when no active Messenger tab is found in Chrome.

    Indicates that Chrome is reachable but no tab with a messenger.com
    URL and type 'page' exists in the debug target list.
    """
