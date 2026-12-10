#
# Copyright (c) 2026, Voicefinder
#
# SPDX-License-Identifier: BSD 2-Clause License
#

"""Voicefinder text-to-speech service for Pipecat.

Uses the Voicefinder REST API (https://api.voicefinder.io/v1) and its Voyager 1
model: 800+ realistic voices in 55+ languages and accents, emotion tags and
natural-language direction.
"""

from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import Any

import aiohttp
from loguru import logger

from pipecat.frames.frames import ErrorFrame, Frame
from pipecat.services.settings import TTSSettings
from pipecat.services.tts_service import TTSService
from pipecat.transcriptions.language import Language
from pipecat.utils.tracing.service_decorators import traced_tts
from pipecat.utils.types import NOT_GIVEN, NotGiven

from pipecat_voicefinder.wav import WavStreamParser, pcm_from_wav_stream

DEFAULT_BASE_URL = "https://api.voicefinder.io/v1"

# Abigail, English (United States). List others with GET /v1/voices.
DEFAULT_VOICE_ID = "ece473e1-5f02-44b3-9042-3f25d79f6679"

# WAV rates the API delivers natively. 8 and 16 kHz are resampled on our side
# with an anti-alias filter (and watermarked at that rate), for telephony.
NATIVE_WAV_RATES = (8000, 16000, 24000, 44100, 48000)


def output_format_for(sample_rate: int) -> str:
    """Pick the ``output_format`` that best matches a pipeline sample rate.

    Args:
        sample_rate: The pipeline's output sample rate.

    Returns:
        ``wav_<rate>`` for a rate the API delivers natively, otherwise
        ``wav_24000`` (the model's own rate); Pipecat resamples the rest.
    """
    if sample_rate in NATIVE_WAV_RATES:
        return f"wav_{sample_rate}"
    return "wav_24000"


@dataclass
class VoicefinderTTSSettings(TTSSettings):
    """Runtime-updatable settings for :class:`VoicefinderHttpTTSService`.

    Parameters:
        speed: Speaking rate, 0.85 to 1.25 (1.0 by default; up to 1.15 gives
            the cleanest diction).
        style_id: A voice style from the ``styles`` list of GET /v1/voices.
        emotion_intensity: How strongly emotion tags such as ``[excited]``
            come through, 1 (natural) to 6.
        instruct: A short read-style hint in your own words, up to 100
            characters (e.g. ``"warm, unhurried customer service"``).
    """

    speed: float | None | NotGiven = field(default_factory=lambda: NOT_GIVEN)
    style_id: str | None | NotGiven = field(default_factory=lambda: NOT_GIVEN)
    emotion_intensity: float | None | NotGiven = field(default_factory=lambda: NOT_GIVEN)
    instruct: str | None | NotGiven = field(default_factory=lambda: NOT_GIVEN)


class VoicefinderHttpTTSService(TTSService):
    """Voicefinder HTTP text-to-speech service.

    Each sentence that Pipecat's text aggregator produces is sent to
    ``POST /v1/text-to-speech/{voice_id}/stream`` and the returned 16-bit WAV
    is pushed as ``TTSAudioRawFrame`` chunks. The API generates and marks the
    whole sentence (AudioSeal watermark + C2PA Content Credentials) before
    the first byte is sent, so latency is per sentence, not per token.

    Example::

        async with aiohttp.ClientSession() as session:
            tts = VoicefinderHttpTTSService(
                api_key=os.environ["VOICEFINDER_API_KEY"],
                aiohttp_session=session,
                settings=VoicefinderHttpTTSService.Settings(
                    voice="ece473e1-5f02-44b3-9042-3f25d79f6679",
                    language="en",
                ),
            )
    """

    Settings = VoicefinderTTSSettings
    _settings: Settings

    def __init__(
        self,
        *,
        api_key: str,
        aiohttp_session: aiohttp.ClientSession,
        base_url: str = DEFAULT_BASE_URL,
        sample_rate: int | None = None,
        settings: Settings | None = None,
        **kwargs,
    ):
        """Initialize the Voicefinder TTS service.

        Args:
            api_key: Your Voicefinder API key (``vf_…``).
            aiohttp_session: Shared aiohttp session for HTTP requests.
            base_url: API base URL. Defaults to ``https://api.voicefinder.io/v1``.
            sample_rate: Output sample rate. If None, the pipeline's rate is used.
            settings: Runtime-updatable settings (voice, language, speed…).
            **kwargs: Additional arguments passed to :class:`TTSService`.
        """
        default_settings = self.Settings(
            model="voyager-1",
            voice=DEFAULT_VOICE_ID,
            language="en",
            speed=None,
            style_id=None,
            emotion_intensity=None,
            instruct=None,
        )
        if settings is not None:
            default_settings.apply_update(settings)

        super().__init__(
            sample_rate=sample_rate,
            push_start_frame=True,
            push_stop_frames=True,
            settings=default_settings,
            **kwargs,
        )

        self._api_key = api_key
        self._session = aiohttp_session
        self._base_url = base_url.rstrip("/")

    def can_generate_metrics(self) -> bool:
        """Check if this service can generate processing metrics.

        Returns:
            True, as this service supports metrics.
        """
        return True

    def language_to_service_language(self, language: Language) -> str | None:
        """Convert a Pipecat language to a Voicefinder language code.

        The API accepts ISO 639-1 codes and region tags (``"pt-BR"``); the
        accent comes from the voice.

        Args:
            language: The language to convert.

        Returns:
            The language code to send.
        """
        return str(Language(language).value)

    def _build_payload(self, text: str) -> dict[str, Any]:
        """Build the JSON body of a generation request.

        Args:
            text: The text to synthesize.

        Returns:
            The request body.
        """
        payload: dict[str, Any] = {"text": text, "model_id": self._settings.model or "voyager-1"}
        if self._settings.language:
            payload["language"] = self._settings.language
        if self._settings.speed is not None:
            payload["voice_settings"] = {"speed": self._settings.speed}
        if self._settings.style_id:
            payload["style_id"] = self._settings.style_id
        if self._settings.emotion_intensity is not None:
            payload["emotion_intensity"] = self._settings.emotion_intensity
        if self._settings.instruct:
            payload["instruct"] = self._settings.instruct
        return payload

    @traced_tts
    async def run_tts(self, text: str, context_id: str) -> AsyncGenerator[Frame | None, None]:
        """Generate speech from text with the Voicefinder API.

        Args:
            text: The text to synthesize into speech.
            context_id: The context ID for tracking audio frames.

        Yields:
            Frame: Audio frames with the synthesized speech, or an ErrorFrame.
        """
        logger.debug(f"{self}: Generating TTS [{text}]")

        url = f"{self._base_url}/text-to-speech/{self._settings.voice}/stream"
        headers = {"x-api-key": self._api_key, "Content-Type": "application/json"}
        params = {"output_format": output_format_for(self.sample_rate)}

        try:
            await self.start_ttfb_metrics()

            async with self._session.post(
                url, headers=headers, params=params, json=self._build_payload(text)
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    yield ErrorFrame(
                        error=f"{self} error: HTTP {response.status}: {error_text[:500]}"
                    )
                    return

                await self.start_tts_usage_metrics(text)

                parser = WavStreamParser()
                pcm_iter = pcm_from_wav_stream(response.content.iter_chunked(self.chunk_size), parser)

                first = await anext(pcm_iter, None)
                if first is None or parser.format is None:
                    yield ErrorFrame(error=f"{self} error: empty audio response")
                    return
                if parser.format.channels != 1:
                    yield ErrorFrame(
                        error=f"{self} error: expected mono audio, got {parser.format.channels} channels"
                    )
                    return

                async def _rest():
                    yield first
                    async for pcm in pcm_iter:
                        yield pcm

                async for frame in self._stream_audio_frames_from_iterator(
                    _rest(),
                    in_sample_rate=parser.format.sample_rate,
                    context_id=context_id,
                ):
                    await self.stop_ttfb_metrics()
                    yield frame

        except Exception as e:
            yield ErrorFrame(error=f"{self} error: {e}")
