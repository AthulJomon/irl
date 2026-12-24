"""Sending sign-in codes. The SMS provider is open question Q5, so it sits behind this interface.

Add a provider by writing a class with ``send(phone, message)`` and registering it in ``get_sender``.
"""

import logging
from typing import Protocol

from ..config import get_settings

log = logging.getLogger("irl.sms")


class SmsSender(Protocol):
    def send(self, phone: str, message: str) -> None: ...


class ConsoleSender:
    """Development only: writes the code to the server log instead of sending an SMS."""

    def send(self, phone: str, message: str) -> None:
        log.warning("DEV SMS to %s: %s", phone, message)


class NotConfiguredSender:
    def send(self, phone: str, message: str) -> None:
        raise RuntimeError("No SMS provider is configured (set SMS_PROVIDER).")


_override: SmsSender | None = None


def set_sender(sender: SmsSender | None) -> None:
    global _override
    _override = sender


def get_sender() -> SmsSender:
    if _override is not None:
        return _override
    s = get_settings()
    if s.sms_provider == "console" and s.env == "dev":
        return ConsoleSender()
    return NotConfiguredSender()
