import asyncio
from pathlib import Path
from typing import Dict, Optional, List
import time
import uuid
import traceback

from services.llm_service import LLMService
from services.tts_service import TTSService
from features.podcast_script_generator import PodcastScriptGenerator
from features.audio_processor import AudioProcessor
from core.database import db


class PodcastGenerator:


    def __init__(self, llm_service: LLMService):
        self.llm = llm_service
        self.script_generator = PodcastScriptGenerator(llm_service)
        self.tts_service = TTSService()
        self.audio_processor = AudioProcessor()
        print(" Podcast Generator initialized (Complete Pipeline v4)")

    async def generate_podcast(
        self,
        document_id: str,
        text: str,
        duration_minutes: int = 5,
        style: str = "conversational",
        tts_provider: str = "auto",
        add_music: bool = True,
        topic: str = "",
        voice_pair: str = "american",       # ← NEW: voice accent pair
        callback_progress=None,
    ) -> Optional[Dict]:
        """Generate complete podcast from document text."""

        podcast_id = str(uuid.uuid4())
        start_time = time.time()
        topic      = (topic or "").strip()
        voice_pair = (voice_pair or "american").lower().strip()

        print(f"\n{'='*70}")
        print(f"🎙️ PODCAST GENERATION PIPELINE v4")
        print(f"{'='*70}")
        print(f"Document   : {document_id}")
        print(f"Duration   : {duration_minutes} minutes")
        print(f"Voice pair : {voice_pair}")
        if topic:
            print(f"Topic      : {topic}")
        print(f"Text len   : {len(text)} chars")
        print(f"{'='*70}\n")

        if not text or len(text.strip()) < 200:
            return {
                "success": False,
                "error": "Document text is too short or empty. Please ensure the document processed correctly.",
                "processing_time": round(time.time() - start_time, 2),
            }

        try:
            # Step 1: Generate Script
            if callback_progress:
                await callback_progress(10, "Generating script…")

            print("Step 1: Generating conversational script…")

            script = await self.script_generator.generate_script(
                text=text,
                duration_minutes=duration_minutes,
                style=style,
                topic=topic,
            )

            if not script or not script.get('segments'):
                raise Exception("Script generation returned empty result")

            if len(script['segments']) < 4:
                raise Exception(f"Script too short: only {len(script['segments'])} segments")

            print(f"  Script: {len(script['segments'])} segments, {script.get('word_count', 0)} words")

            # Step 2: TTS audio — pass voice_pair
            if callback_progress:
                await callback_progress(50, "Synthesizing audio voices…")

            print(f" Step 2: Generating audio with TTS [{voice_pair}]…")

            audio_result = await asyncio.to_thread(
                self.tts_service.generate_podcast_audio,
                script,
                voice_pair,     # ← pass the voice pair
            )

            audio_url = None
            if isinstance(audio_result, dict) and audio_result.get('success'):
                audio_url = audio_result.get('audio_url')
            else:
                print(f" Audio generation warning: {audio_result}")

            result = {
                "success":          True,
                "podcast_id":       podcast_id,
                "document_id":      document_id,
                "audio_url":        audio_url,
                "script":           script,
                "segments_count":   len(script['segments']),
                "word_count":       script.get('word_count', 0),
                "processing_time":  round(time.time() - start_time, 2),
                "voice_pair":       voice_pair,
                "metadata": {
                    "title":       script.get('title', 'Untitled Podcast'),
                    "description": script.get('description', ''),
                    "style":       style,
                    "topic":       topic,
                    "voice_pair":  voice_pair,
                    "doc_chars":   len(text),
                },
            }

            try:
                db.add_memory(document_id, 'podcast', podcast_id, str(result))
            except Exception as db_err:
                print(f" Warning: Could not save to DB: {db_err}")

            if callback_progress:
                await callback_progress(100, "Complete!")

            print(f"\n{'='*70}")
            print(f" PODCAST GENERATION COMPLETE")
            print(f"{'='*70}")
            print(f"  Segments       : {result['segments_count']}")
            print(f" Word count     : {result['word_count']}")
            print(f" Voice pair     : {voice_pair}")
            print(f" Processing Time: {result['processing_time']}s")
            print(f" Audio URL      : {audio_url}")
            print(f"{'='*70}\n")

            return result

        except Exception as e:
            print(f"\n{'='*70}")
            print(f" PODCAST GENERATION FAILED")
            print(f"{'='*70}")
            print(f"Error: {e}")
            print(f"{'='*70}\n")
            traceback.print_exc()
            return {
                "success":         False,
                "error":           str(e),
                "processing_time": round(time.time() - start_time, 2),
            }

    async def get_podcast_history(self, document_id: str) -> List[Dict]:
        memories = db.get_memory(document_id, 'podcast')
        podcasts = []
        for memory in memories:
            try:
                import ast
                data = ast.literal_eval(memory['value'])
                podcasts.append(data)
            except Exception:
                pass
        return podcasts