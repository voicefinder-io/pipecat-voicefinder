#
# Copyright (c) 2026, Voicefinder
#
# SPDX-License-Identifier: BSD 2-Clause License
#

"""Incremental WAV parsing for HTTP audio streams.

Voicefinder returns a complete RIFF/WAVE file. Besides ``fmt `` and ``data``
it carries a ``C2PA`` chunk with the Content Credentials of the audio, which
usually comes *after* the samples. A fixed 44-byte header strip would play
that manifest as noise, so this module walks the chunks and only yields the
bytes inside ``data``.
"""

import struct
from collections.abc import AsyncIterator
from dataclasses import dataclass


class WavFormatError(ValueError):
    """Raised when the stream is not a 16-bit PCM WAV file."""


@dataclass
class WavFormat:
    """The audio format read from the ``fmt `` chunk.

    Parameters:
        sample_rate: Samples per second.
        channels: Number of channels.
        bits_per_sample: Bits per sample.
    """

    sample_rate: int
    channels: int
    bits_per_sample: int


class WavStreamParser:
    """Turns a WAV byte stream into raw PCM, chunk by chunk.

    Feed it bytes with :meth:`feed`; it returns the PCM bytes found so far.
    :attr:`format` is set as soon as the ``fmt `` chunk has been read.
    """

    _HEADER = 12

    def __init__(self):
        """Initialize an empty parser."""
        self._buffer = bytearray()
        self._header_done = False
        self._data_left: int | None = None  # bytes of "data" still to emit
        self._skip_left = 0  # bytes of a non-audio chunk still to skip
        self._done = False
        self.format: WavFormat | None = None

    def feed(self, chunk: bytes) -> bytes:
        """Add bytes from the stream and return the PCM they complete.

        Args:
            chunk: The next bytes of the HTTP body.

        Returns:
            The PCM bytes (possibly empty) available after this chunk.
        """
        if self._done:
            return b""
        self._buffer.extend(chunk)
        out = bytearray()

        while True:
            if not self._header_done:
                if len(self._buffer) < self._HEADER:
                    break
                if self._buffer[0:4] != b"RIFF" or self._buffer[8:12] != b"WAVE":
                    raise WavFormatError("Response is not a RIFF/WAVE file")
                del self._buffer[: self._HEADER]
                self._header_done = True
                continue

            if self._data_left is not None:
                take = min(self._data_left, len(self._buffer))
                if take == 0 and self._data_left > 0:
                    break
                out.extend(self._buffer[:take])
                del self._buffer[:take]
                self._data_left -= take
                if self._data_left == 0:
                    # Everything after the samples (C2PA manifest…) is metadata.
                    self._done = True
                    self._buffer.clear()
                break

            if self._skip_left:
                take = min(self._skip_left, len(self._buffer))
                del self._buffer[:take]
                self._skip_left -= take
                if self._skip_left:
                    break
                continue

            if len(self._buffer) < 8:
                break
            chunk_id = bytes(self._buffer[0:4])
            (size,) = struct.unpack("<I", self._buffer[4:8])
            padded = size + (size & 1)

            if chunk_id == b"fmt ":
                if len(self._buffer) < 8 + padded:
                    break
                fmt_tag, channels, rate, _, _, bits = struct.unpack("<HHIIHH", self._buffer[8:24])
                if fmt_tag not in (1, 0xFFFE) or bits != 16:
                    raise WavFormatError(f"Unsupported WAV encoding (tag {fmt_tag}, {bits} bits)")
                self.format = WavFormat(rate, channels, bits)
                del self._buffer[: 8 + padded]
                continue

            if chunk_id == b"data":
                if self.format is None:
                    raise WavFormatError("WAV data chunk before fmt chunk")
                del self._buffer[:8]
                # 0 or 0xFFFFFFFF: length unknown, read until the end of the body.
                self._data_left = size if size not in (0, 0xFFFFFFFF) else 1 << 62
                continue

            del self._buffer[:8]
            self._skip_left = padded

        return bytes(out)


async def pcm_from_wav_stream(
    iterator: AsyncIterator[bytes], parser: WavStreamParser
) -> AsyncIterator[bytes]:
    """Yield the PCM bytes of a WAV byte stream.

    Args:
        iterator: The HTTP body, chunk by chunk.
        parser: The parser to use; its ``format`` is set before the first yield.

    Yields:
        Raw 16-bit little-endian PCM bytes.
    """
    async for chunk in iterator:
        pcm = parser.feed(chunk)
        if pcm:
            yield pcm
