import aiohttp
import pytest

from pipecat_voicefinder import VoicefinderHttpTTSService


@pytest.mark.asyncio
async def test_payload_only_sends_given_settings():
    async with aiohttp.ClientSession() as session:
        tts = VoicefinderHttpTTSService(
            api_key="vf_test",
            aiohttp_session=session,
            settings=VoicefinderHttpTTSService.Settings(voice="abc", language="es", speed=1.1),
        )
        payload = tts._build_payload("Hola")
    assert payload == {
        "text": "Hola",
        "model_id": "voyager-1",
        "language": "es",
        "voice_settings": {"speed": 1.1},
    }
    assert tts._settings.voice == "abc"
