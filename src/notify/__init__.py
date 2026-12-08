"""Zero-dependency multi-channel notification package for US Flood Ad Radar."""

from src.notify.channels import BaseNotifier, build_default_channels
from src.notify.dispatcher import NotificationDispatcher
from src.notify.models import AlertPayload, JSON_UTF8_HEADERS, serialize_json_utf8, truncate_utf8_bytes

__all__ = [
    "AlertPayload",
    "BaseNotifier",
    "JSON_UTF8_HEADERS",
    "NotificationDispatcher",
    "build_default_channels",
    "serialize_json_utf8",
    "truncate_utf8_bytes",
]
