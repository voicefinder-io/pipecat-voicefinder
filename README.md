# pipecat-voicefinder

[Voicefinder](https://voicefinder.io) text-to-speech for [Pipecat](https://github.com/pipecat-ai/pipecat) voice agents.

Voicefinder's Voyager 1 model gives your bot realistic voices in 55+ languages and accents (800+ voices, including US, British, Australian and Indian English, Spanish from Spain and Latin America, Brazilian Portuguese, French, German, Catalan…), with emotion tags such as `[cheerful]` or `[whispers]` and natural-language direction ("warm, unhurried customer service"). Every clip carries an AudioSeal watermark and C2PA Content Credentials.

This integration is built and maintained by Voicefinder, the company behind the API.

## How it works

`VoicefinderHttpTTSService` is an HTTP `TTSService`. For each sentence that Pipecat's text aggregator produces, it calls `POST /v1/text-to-speech/{voice_id}/stream` and pushes the returned 16-bit mono PCM as `TTSAudioRawFrame`s.

- **Sample rate follows the pipeline.** The service asks for `wav_8000`, `wav_16000`, `wav_24000`, `wav_44100` or `wav_48000` to match your `PipelineParams`; for telephony (8 kHz) the API downsamples with an anti-alias filter before marking the audio. Other rates are resampled by Pipecat.
- **Latency is per sentence.** The API generates and marks each sentence completely before sending the first byte, because C2PA credentials are signed over the whole file. Expect the first audio of a turn once its first sentence is ready, not word by word.
- The WAV parser walks the RIFF chunks, so the `C2PA` metadata chunk is never played as noise.

## Installation

```bash
pip install "pipecat-voicefinder @ git+https://github.com/voicefinder-io/pipecat-voicefinder"
# or
uv add "pipecat-voicefinder @ git+https://github.com/voicefinder-io/pipecat-voicefinder"
```

A PyPI release (`pip install pipecat-voicefinder`) is coming.

## Prerequisites

1. A Voicefinder account and an API key (`vf_…`) from <https://voicefinder.io/en/developers>.
2. `VOICEFINDER_API_KEY` in your environment.

## Usage

```python
import os

import aiohttp
from pipecat.pipeline.pipeline import Pipeline

from pipecat_voicefinder import VoicefinderHttpTTSService

async with aiohttp.ClientSession() as session:
    tts = VoicefinderHttpTTSService(
        api_key=os.environ["VOICEFINDER_API_KEY"],
        aiohttp_session=session,
        settings=VoicefinderHttpTTSService.Settings(
            voice="ece473e1-5f02-44b3-9042-3f25d79f6679",  # Abigail, English (United States)
            language="en",
            speed=1.05,
            instruct="warm, unhurried customer service",
        ),
    )

    pipeline = Pipeline([transport.input(), stt, user_aggregator, llm, tts, transport.output(), assistant_aggregator])
```

### Settings

All of these can change mid-call with a `TTSUpdateSettingsFrame`.

| Setting | What it does |
|---|---|
| `voice` | `voice_id` from `GET /v1/voices` |
| `language` | Language of the text: `"en"`, `"es"`, `"pt-BR"`… or a Pipecat `Language` (the accent comes from the voice) |
| `speed` | 0.85 to 1.25 (1.0 by default) |
| `style_id` | One of the voice's recorded styles (`styles` in `GET /v1/voices`) |
| `emotion_intensity` | How strongly tags like `[excited]` come through, 1 to 6 |
| `instruct` | A read-style hint in your own words, up to 100 characters |

Constructor-only: `api_key`, `aiohttp_session`, `base_url`, `sample_rate`.

Emotion tags go straight in the text your LLM writes, at the start of a sentence: `[cheerful] Great news, your order shipped today.` Tags are not read aloud.

### Find a voice

Listing voices is free (no credits):

```bash
VOICEFINDER_API_KEY=vf_... python examples/list_voices.py en
```

```python
from pipecat_voicefinder import list_voices

voices = await list_voices(session, api_key, language="en", gender="female")
```

## Run the example

`examples/foundational.py` is a complete bot: local Whisper for speech recognition, OpenAI for the conversation and Voicefinder for the voice.

```bash
pip install "pipecat-ai[webrtc,whisper,openai,runner]" python-dotenv \
    "pipecat-voicefinder @ git+https://github.com/voicefinder-io/pipecat-voicefinder"
cp env.example .env   # fill in your keys
python examples/foundational.py
```

Open <http://localhost:7860> and talk to the bot.

## Compatibility

Tested with Pipecat v1.18.0 and Python 3.11+.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

## Links

- Voicefinder API docs: <https://voicefinder.io/en/developers/docs>
- OpenAPI: <https://voicefinder.io/openapi.json>
- Text to speech API: <https://voicefinder.io/en/text-to-speech-api>
- Support: support@voicefinder.io

## License

BSD 2-Clause, like Pipecat. The Voicefinder service is subject to its [terms](https://voicefinder.io/legal/terms).
