#
# Copyright (c) 2026, Voicefinder
#
# SPDX-License-Identifier: BSD 2-Clause License
#

"""Helpers to browse the Voicefinder voice catalogue (read-only, free)."""

from typing import Any

import aiohttp

from pipecat_voicefinder.tts import DEFAULT_BASE_URL


async def list_voices(
    session: aiohttp.ClientSession,
    api_key: str,
    *,
    language: str | None = None,
    gender: str | None = None,
    search: str | None = None,
    page_size: int = 100,
    max_pages: int = 20,
    base_url: str = DEFAULT_BASE_URL,
) -> list[dict[str, Any]]:
    """List voices with ``GET /v1/voices``, following pagination.

    Listing voices does not spend credits.

    Args:
        session: An aiohttp session.
        api_key: Your Voicefinder API key.
        language: Filter by language (``"en"``, ``"es"``, ``"pt-BR"``…).
        gender: Filter by gender: ``female``, ``male`` or ``neutral``.
        search: Filter by voice name (partial match).
        page_size: Voices per page, 1 to 100.
        max_pages: Safety cap on the number of pages fetched.
        base_url: API base URL.

    Returns:
        The voices, each with ``voice_id``, ``name``, ``language``, ``gender``,
        ``labels`` (accent, use case…), ``styles`` and ``preview_url``.
    """
    params: dict[str, Any] = {"page_size": page_size}
    for key, value in (("language", language), ("gender", gender), ("search", search)):
        if value:
            params[key] = value

    voices: list[dict[str, Any]] = []
    for _ in range(max_pages):
        async with session.get(
            f"{base_url.rstrip('/')}/voices", headers={"x-api-key": api_key}, params=params
        ) as response:
            response.raise_for_status()
            data = await response.json()
        voices.extend(data.get("voices", []))
        token = data.get("next_page_token")
        if not data.get("has_more") or not token:
            break
        params["next_page_token"] = token
    return voices
