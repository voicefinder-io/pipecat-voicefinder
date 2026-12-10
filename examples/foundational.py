#
# Copyright (c) 2026, Voicefinder
#
# SPDX-License-Identifier: BSD 2-Clause License
#

"""A voice bot that answers with a Voicefinder voice.

Speech in: local Whisper. Thinking: OpenAI. Speech out: Voicefinder.

    pip install "pipecat-ai[webrtc,whisper,openai,runner]" python-dotenv \
        "pipecat-voicefinder @ git+https://github.com/voicefinder-io/pipecat-voicefinder"
    export VOICEFINDER_API_KEY=vf_...  OPENAI_API_KEY=sk-...
    python examples/foundational.py        # then open http://localhost:7860
"""

import os

import aiohttp
from dotenv import load_dotenv
from loguru import logger

from pipecat.frames.frames import LLMRunFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineWorker, ProcessorUnusablePolicy
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair
from pipecat.runner.types import RunnerArguments
from pipecat.runner.utils import create_transport
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.services.whisper.stt import WhisperSTTService
from pipecat.transports.base_transport import BaseTransport
from pipecat.workers.runner import WorkerRunner

from pipecat_voicefinder import VoicefinderHttpTTSService

load_dotenv(override=True)


async def run_bot(transport: BaseTransport, runner_args: RunnerArguments):
    logger.info("Starting bot")

    async with aiohttp.ClientSession() as session:
        stt = WhisperSTTService()

        tts = VoicefinderHttpTTSService(
            api_key=os.environ["VOICEFINDER_API_KEY"],
            aiohttp_session=session,
            settings=VoicefinderHttpTTSService.Settings(
                # Abigail, English (United States). Find others with list_voices().
                voice="ece473e1-5f02-44b3-9042-3f25d79f6679",
                language="en",
                instruct="warm, unhurried customer service",
            ),
        )

        llm = OpenAILLMService(
            api_key=os.environ["OPENAI_API_KEY"],
            settings=OpenAILLMService.Settings(
                system_instruction="You are a helpful assistant in a voice conversation. Your answers are spoken aloud, so avoid emojis, lists or formatting. Keep them short.",
            ),
        )

        context = LLMContext()
        user_aggregator, assistant_aggregator = LLMContextAggregatorPair(context)

        pipeline = Pipeline(
            [
                transport.input(),
                stt,
                user_aggregator,
                llm,
                tts,
                transport.output(),
                assistant_aggregator,
            ]
        )

        worker = PipelineWorker(
            pipeline,
            idle_timeout_secs=runner_args.pipeline_idle_timeout_secs,
            processor_unusable_policy=ProcessorUnusablePolicy.END,
        )
        runner = WorkerRunner(handle_sigint=runner_args.handle_sigint)
        await runner.add_workers(worker)

        @transport.event_handler("on_client_connected")
        async def on_client_connected(transport, client):
            logger.info("Client connected")
            context.add_message(
                {"role": "developer", "content": "Please introduce yourself to the user."}
            )
            await worker.queue_frames([LLMRunFrame()])

        @transport.event_handler("on_client_disconnected")
        async def on_client_disconnected(transport, client):
            logger.info("Client disconnected")
            await runner.cancel()

        await runner.run()


async def bot(runner_args: RunnerArguments):
    """Main bot entry point compatible with Pipecat Cloud."""
    transport = await create_transport(runner_args)
    await run_bot(transport, runner_args)


if __name__ == "__main__":
    from pipecat.runner.run import main

    main()
