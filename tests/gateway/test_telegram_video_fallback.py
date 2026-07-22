"""Regression tests for Telegram outbound video delivery fallback."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from gateway.config import PlatformConfig
from plugins.platforms.telegram.adapter import TelegramAdapter


@pytest.mark.asyncio
async def test_large_video_routes_directly_to_forced_document(tmp_path):
    """Videos above the default threshold bypass native video processing."""
    video = tmp_path / "large-reel.mp4"
    with video.open("wb") as handle:
        handle.seek(16 * 1024 * 1024)
        handle.write(b"0")

    adapter = TelegramAdapter(PlatformConfig(enabled=True, token="fake-token"))
    adapter._bot = MagicMock()
    adapter._bot.send_video = AsyncMock()
    adapter._bot.send_document = AsyncMock()
    adapter._send_with_dm_topic_reply_anchor_retry = AsyncMock(
        return_value=SimpleNamespace(message_id=84)
    )

    result = await adapter.send_video(
        chat_id="5867299157",
        video_path=str(video),
        caption="Large reel",
    )

    assert result.success is True
    assert result.message_id == "84"
    adapter._send_with_dm_topic_reply_anchor_retry.assert_awaited_once()
    document_call = adapter._send_with_dm_topic_reply_anchor_retry.await_args.args
    assert document_call[0] is adapter._bot.send_document
    assert document_call[1]["disable_content_type_detection"] is True


@pytest.mark.asyncio
async def test_send_video_timeout_retries_as_forced_document(tmp_path):
    """A timed-out native video upload must retry as a downloadable document."""
    video = tmp_path / "final-reel.mp4"
    video.write_bytes(b"fake-mp4")

    adapter = TelegramAdapter(PlatformConfig(enabled=True, token="fake-token"))
    adapter._bot = MagicMock()
    adapter._bot.send_video = AsyncMock()
    adapter._bot.send_document = AsyncMock()
    adapter._send_with_dm_topic_reply_anchor_retry = AsyncMock(
        side_effect=[TimeoutError("Timed out"), SimpleNamespace(message_id=42)]
    )

    result = await adapter.send_video(
        chat_id="5867299157",
        video_path=str(video),
        caption="Final reel",
    )

    assert result.success is True
    assert result.message_id == "42"
    assert adapter._send_with_dm_topic_reply_anchor_retry.await_count == 2

    video_call, document_call = (
        call.args
        for call in adapter._send_with_dm_topic_reply_anchor_retry.await_args_list
    )
    assert video_call[0] is adapter._bot.send_video
    assert document_call[0] is adapter._bot.send_document
    assert document_call[1]["filename"] == "final-reel.mp4"
    assert document_call[1]["disable_content_type_detection"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize("threshold_mb", [32, 0])
async def test_large_video_respects_custom_or_disabled_threshold(
    tmp_path, threshold_mb
):
    """A custom higher threshold or zero keeps large videos on send_video."""
    video = tmp_path / "large-reel.mp4"
    with video.open("wb") as handle:
        handle.seek(16 * 1024 * 1024)
        handle.write(b"0")

    adapter = TelegramAdapter(
        PlatformConfig(
            enabled=True,
            token="fake-token",
            extra={"video_document_threshold_mb": threshold_mb},
        )
    )
    adapter._bot = MagicMock()
    adapter._bot.send_video = AsyncMock()
    adapter._bot.send_document = AsyncMock()
    adapter._send_with_dm_topic_reply_anchor_retry = AsyncMock(
        return_value=SimpleNamespace(message_id=85)
    )

    result = await adapter.send_video(chat_id="5867299157", video_path=str(video))

    assert result.success is True
    media_call = adapter._send_with_dm_topic_reply_anchor_retry.await_args.args
    assert media_call[0] is adapter._bot.send_video


@pytest.mark.asyncio
@pytest.mark.parametrize("threshold_mb", ["abc", -1, "nan", "inf"])
async def test_invalid_threshold_falls_back_to_safe_default(tmp_path, threshold_mb):
    """Invalid threshold values retain the safe 15 MiB document default."""
    video = tmp_path / "large-reel.mp4"
    with video.open("wb") as handle:
        handle.seek(16 * 1024 * 1024)
        handle.write(b"0")

    adapter = TelegramAdapter(
        PlatformConfig(
            enabled=True,
            token="fake-token",
            extra={"video_document_threshold_mb": threshold_mb},
        )
    )
    adapter._bot = MagicMock()
    adapter._bot.send_video = AsyncMock()
    adapter._bot.send_document = AsyncMock()
    adapter._send_with_dm_topic_reply_anchor_retry = AsyncMock(
        return_value=SimpleNamespace(message_id=86)
    )

    result = await adapter.send_video(chat_id="5867299157", video_path=str(video))

    assert result.success is True
    media_call = adapter._send_with_dm_topic_reply_anchor_retry.await_args.args
    assert media_call[0] is adapter._bot.send_document
