"""Print Voicefinder voices for a language (free: listing spends no credits).

    VOICEFINDER_API_KEY=vf_... python examples/list_voices.py en
"""

import asyncio
import os
import sys

import aiohttp

from pipecat_voicefinder import list_voices


async def main():
    language = sys.argv[1] if len(sys.argv) > 1 else "en"
    async with aiohttp.ClientSession() as session:
        voices = await list_voices(session, os.environ["VOICEFINDER_API_KEY"], language=language)
    for v in voices:
        accent = (v.get("labels") or {}).get("accent", "")
        print(f"{v['voice_id']}  {v['name']:<14} {v['language']:<26} {v['gender']:<7} {accent}")
    print(f"{len(voices)} voices")


if __name__ == "__main__":
    asyncio.run(main())
