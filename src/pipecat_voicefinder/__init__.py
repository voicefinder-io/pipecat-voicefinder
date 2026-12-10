#
# Copyright (c) 2026, Voicefinder
#
# SPDX-License-Identifier: BSD 2-Clause License
#

"""Voicefinder text-to-speech for Pipecat."""

from pipecat_voicefinder.tts import (
    DEFAULT_VOICE_ID,
    VoicefinderHttpTTSService,
    VoicefinderTTSSettings,
    output_format_for,
)
from pipecat_voicefinder.voices import list_voices

__all__ = [
    "DEFAULT_VOICE_ID",
    "VoicefinderHttpTTSService",
    "VoicefinderTTSSettings",
    "list_voices",
    "output_format_for",
]

__version__ = "0.1.0"
