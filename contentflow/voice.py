"""Provider adapters. Secrets are read from the environment, never persisted."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path


def synthesize(text: str, output: Path, provider: str, voice_id: str | None = None, *, model_id: str | None = None) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".partial.mp3")
    try:
        if provider == "elevenlabs":
            key = os.getenv("ELEVENLABS_API_KEY")
            selected = voice_id or os.getenv("ELEVENLABS_VOICE_ID")
            if not key or not selected:
                raise RuntimeError("Set ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID (or --voice-id).")
            from elevenlabs import ElevenLabs

            client = ElevenLabs(api_key=key)
            audio = client.text_to_speech.convert(
                text=text,
                voice_id=selected,
                model_id=model_id or os.getenv("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2"),
                output_format="mp3_44100_128",
            )
            with temporary.open("wb") as file:
                for chunk in audio:
                    if chunk:
                        file.write(chunk)
        elif provider == "edge":
            import edge_tts

            selected = voice_id or "es-ES-AlvaroNeural"
            asyncio.run(edge_tts.Communicate(text, voice=selected).save(str(temporary)))
        else:
            raise ValueError(f"Unknown voice provider: {provider}")
        if not temporary.is_file() or temporary.stat().st_size == 0:
            raise RuntimeError("Voice provider returned an empty audio file.")
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
