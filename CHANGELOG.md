# Changelog

## 0.1.0 (2026-12-10)

- First release: `VoicefinderHttpTTSService` for Pipecat, on `POST /v1/text-to-speech/{voice_id}/stream`.
- Output rate follows the pipeline: native WAV at 8, 16, 24, 44.1 and 48 kHz (8 kHz for telephony); other rates are resampled by Pipecat.
- WAV parsing walks the RIFF chunks, so the C2PA Content Credentials chunk is never played as audio.
- Runtime settings: voice, language, speed, style_id, emotion_intensity, instruct.
- `list_voices()` helper for `GET /v1/voices`.
- Tested with Pipecat v1.18.0.
