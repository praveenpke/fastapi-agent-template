"""LLM provider layer.

Uses Anthropic Claude (via langchain-anthropic) when ANTHROPIC_API_KEY is set;
otherwise falls back to a deterministic fake model so the app and its tests run
with no key and no network access.
"""

from __future__ import annotations

import logging

from langchain_core.language_models.chat_models import BaseChatModel

from app.agent.fake_llm import FakeToolCallingChatModel
from app.config import Settings

logger = logging.getLogger(__name__)


def get_chat_model(settings: Settings) -> tuple[BaseChatModel, str]:
    """Return (model, provider_name)."""
    if settings.anthropic_api_key:
        from langchain_anthropic import ChatAnthropic

        logger.info("LLM provider: anthropic (%s)", settings.anthropic_model)
        # Note: newer Claude models (Opus 4.7+) reject temperature/top_p —
        # do not set sampling params here.
        return (
            ChatAnthropic(
                model=settings.anthropic_model,
                api_key=settings.anthropic_api_key,
                max_tokens=4096,
            ),
            "anthropic",
        )

    logger.info("LLM provider: fake (no ANTHROPIC_API_KEY set)")
    return FakeToolCallingChatModel(), "fake"
