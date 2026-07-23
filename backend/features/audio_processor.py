import os
import re
from pathlib import Path
from typing import List, Dict, Optional
import time

# Try importing Pydub for audio manipulation
try:
    from pydub import AudioSegment
    from pydub.effects import normalize, compress_dynamic_range
    PYDUB_AVAILABLE = True
except ImportError:
    PYDUB_AVAILABLE = False
    print("⚠️ pydub not available - audio mixing disabled. Install with: pip install pydub")

from core.config import Config
from services.tts_service import TTSService

class AudioProcessor:
    """
    Professional audio mixing and processing.
    Combines TTS segments, cleans text, and applies audio mastering.
    """

    def __init__(self):
        # Setup directories
        self.output_dir = Config.UPLOAD_DIR / "podcasts"
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.music_dir = Config.CACHE_DIR / "music"
        self.music_dir.mkdir(parents=True, exist_ok=True)

        # Initialize TTS
        self.tts_service = TTSService()
        
        print(f"✓ Audio Processor initialized")
        print(f"  pydub: {'✓' if PYDUB_AVAILABLE else '✗'}")

    def clean_text_for_audio(self, text: str) -> str:

        # Remove content inside parentheses (e.g., "(Laughs)", "(sigh)")
        text = re.sub(r'\s*\(.*?\)\s*', ' ', text)
        
        # Remove content inside brackets (e.g., "[Music]", "[Applause]")
        text = re.sub(r'\s*\[.*?\]\s*', ' ', text)
        
        # Remove explicit speaker labels if they slipped in (e.g., "Alex: ")
        text = re.sub(r'^(Host\s?\d|Alex|Sam|Speaker):\s*', '', text, flags=re.IGNORECASE)
        
        return text.strip()

    async def create_podcast(
        self,
        script: List[Dict],
        output_name: str,
        add_music: bool = True,
        normalize_audio: bool = True
    ) -> Optional[Path]:

        if not PYDUB_AVAILABLE:
            print("✗ pydub not installed - cannot process audio")
            return None

        print(f"\n🎙️ STARTING AUDIO PRODUCTION: {output_name}")
        print(f"  Segments to process: {len(script)}")

        try:
            # --- Phase 1: Generate TTS Segments ---
            generated_segments = []
            
            for i, segment in enumerate(script):
                raw_text = segment.get("text", "")
                speaker = segment.get("speaker", "host1").lower()

                # 1. Clean the text (Remove stage directions)
                clean_text = self.clean_text_for_audio(raw_text)
                
                if not clean_text:
                    print(f"  Segment {i+1} was empty after cleaning. Skipping.")
                    continue

                # 2. Select Voice
                # Mapping 'host1' (Alex) to a distinct voice and 'host2' (Sam) to another
                if "host2" in speaker or "sam" in speaker:
                    voice_id = "en_US-libritts-high" # Deep/Calm voice
                else:
                    voice_id = "en_US-lessac-medium" # Energetic/Clear voice

                print(f"  🎤 Seg {i+1}/{len(script)} ({speaker}): {clean_text[:30]}...")
                
                # 3. Generate Audio
                audio_path = self.tts_service.generate_audio(clean_text, voice_id)

                if audio_path and os.path.exists(audio_path):
                    generated_segments.append(AudioSegment.from_file(str(audio_path)))
                else:
                    print(f"  Failed to generate audio for segment {i+1}")

            if not generated_segments:
                print("  ✗ No audio segments were generated successfully.")
                return None

            # --- Phase 2: Stitching & Mixing ---
            print(f"  Stitching {len(generated_segments)} audio clips...")
            
            # Start with a small silence
            combined_audio = AudioSegment.silent(duration=500)

            for i, clip in enumerate(generated_segments):
                # Add the clip
                combined_audio += clip
                
                # Add natural pause between speakers (shorter than paragraph breaks)
                # Vary slightly for natural feel (300ms to 600ms)
                pause_duration = 350 if i < len(generated_segments) - 1 else 1000
                combined_audio += AudioSegment.silent(duration=pause_duration)

            # --- Phase 3: Mastering ---
            print("  Mastering audio (Normalization & Compression)...")

            if normalize_audio:
                # Normalize peak volume to -1.0 dBFS
                combined_audio = normalize(combined_audio, headroom=1.0)
                
                # Apply light dynamic compression to even out loud/quiet parts
                combined_audio = compress_dynamic_range(
                    combined_audio, 
                    threshold=-20.0, 
                    ratio=3.0, 
                    attack=5.0, 
                    release=50.0
                )

            # Fade In / Fade Out (Professional touch)
            combined_audio = combined_audio.fade_in(500).fade_out(1000)

            # --- Phase 4: Export ---
            output_file = self.output_dir / f"{output_name}.mp3"
            
            print(f" Exporting final mix to {output_file.name}...")
            
            combined_audio.export(
                str(output_file),
                format="mp3",
                bitrate="192k",       # High quality bitrate
                tags={                # Add MP3 metadata
                    "title": output_name.replace("_", " ").title(),
                    "artist": "AI Podcast Generator",
                    "album": "Deep Dive Episodes"
                }
            )

            # Final Stats
            duration_sec = len(combined_audio) / 1000
            file_size_mb = output_file.stat().st_size / (1024 * 1024)
            
            print(f"\n PODCAST COMPLETE")
            print(f"   File: {output_file}")
            print(f"  ⏱ Duration: {int(duration_sec // 60)}:{int(duration_sec % 60):02d}")
            print(f"   Size: {file_size_mb:.2f} MB")

            return output_file

        except Exception as e:
            print(f"\n CRITICAL AUDIO ERROR: {e}")
            import traceback
            traceback.print_exc()
            return None

    def get_audio_info(self, audio_file: Path) -> dict:
        """Helper to get file metadata for the frontend"""
        if not PYDUB_AVAILABLE or not audio_file.exists():
            return {}
        
        try:
            audio = AudioSegment.from_file(str(audio_file))
            return {
                "duration_seconds": len(audio) / 1000,
                "duration_formatted": f"{int(len(audio)/60000)}:{int((len(audio)%60000)/1000):02d}",
                "file_size_mb": round(audio_file.stat().st_size / (1024 * 1024), 2)
            }
        except Exception:
            return {"error": "Could not read audio file"}