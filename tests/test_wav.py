import struct

import pytest

from pipecat_voicefinder.tts import output_format_for
from pipecat_voicefinder.wav import WavFormatError, WavStreamParser


def _wav(pcm: bytes, rate: int = 8000, trailer: bytes = b"") -> bytes:
    fmt = struct.pack("<HHIIHH", 1, 1, rate, rate * 2, 2, 16)
    body = b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt
    body += b"data" + struct.pack("<I", len(pcm)) + pcm
    if trailer:
        body += b"C2PA" + struct.pack("<I", len(trailer)) + trailer
    return b"RIFF" + struct.pack("<I", len(body)) + body


@pytest.mark.parametrize("step", [1, 3, 7, 44, 4096])
def test_parser_yields_only_data_chunk(step):
    pcm = bytes(range(256)) * 10
    blob = _wav(pcm, trailer=b"manifest-bytes" * 50)
    parser = WavStreamParser()
    out = b"".join(parser.feed(blob[i : i + step]) for i in range(0, len(blob), step))
    assert out == pcm
    assert parser.format.sample_rate == 8000
    assert parser.format.channels == 1


def test_parser_skips_unknown_chunks_before_data():
    pcm = b"\x01\x00" * 100
    blob = _wav(pcm, rate=24000)
    # Insert a LIST chunk between fmt and data.
    idx = blob.index(b"data")
    extra = b"LIST" + struct.pack("<I", 5) + b"abcde\x00"
    blob = blob[:idx] + extra + blob[idx:]
    parser = WavStreamParser()
    assert parser.feed(blob) == pcm
    assert parser.format.sample_rate == 24000


def test_parser_rejects_non_wav():
    with pytest.raises(WavFormatError):
        WavStreamParser().feed(b'{"error": "not audio"}')


def test_output_format_for():
    assert output_format_for(8000) == "wav_8000"
    assert output_format_for(16000) == "wav_16000"
    assert output_format_for(48000) == "wav_48000"
    assert output_format_for(22050) == "wav_24000"
