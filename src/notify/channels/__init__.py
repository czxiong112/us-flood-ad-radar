"""Registry of built-in zero-dependency notification channels."""

from __future__ import annotations

from src.notify.channels.bark import BarkNotifier
from src.notify.channels.base import BaseNotifier
from src.notify.channels.dingtalk import DingTalkNotifier
from src.notify.channels.discord import DiscordNotifier
from src.notify.channels.feishu import FeishuNotifier
from src.notify.channels.generic_webhook import GenericWebhookNotifier
from src.notify.channels.ntfy import NtfyNotifier
from src.notify.channels.resend_email import ResendEmailNotifier
from src.notify.channels.slack import SlackNotifier
from src.notify.channels.smtp_email import SmtpEmailNotifier
from src.notify.channels.telegram import TelegramNotifier
from src.notify.channels.wecom import WeComNotifier

DEFAULT_CHANNEL_CLASSES: tuple[type[BaseNotifier], ...] = (
    WeComNotifier,
    FeishuNotifier,
    DiscordNotifier,
    ResendEmailNotifier,
    TelegramNotifier,
    DingTalkNotifier,
    BarkNotifier,
    NtfyNotifier,
    SlackNotifier,
    GenericWebhookNotifier,
    SmtpEmailNotifier,
)


def build_default_channels() -> list[BaseNotifier]:
    """Instantiate all 11 built-in notification channel plugins."""
    return [cls() for cls in DEFAULT_CHANNEL_CLASSES]


__all__ = [
    "BaseNotifier",
    "BarkNotifier",
    "DEFAULT_CHANNEL_CLASSES",
    "DingTalkNotifier",
    "DiscordNotifier",
    "FeishuNotifier",
    "GenericWebhookNotifier",
    "NtfyNotifier",
    "ResendEmailNotifier",
    "SlackNotifier",
    "SmtpEmailNotifier",
    "TelegramNotifier",
    "WeComNotifier",
    "build_default_channels",
]
