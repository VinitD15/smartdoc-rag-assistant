import time
import os
from pathlib import Path
from typing import Dict, Optional, List

try:
    import cv2  # type: ignore  # optional — only needed for video processing
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

from core.config import Config
from services.llm_service import LLMService


class VideoProcessor:
    """Process video files with frame extraction and AI Vision"""
    
    def __init__(self, llm_service: Optional[LLMService] = None):
        """
        Initialize Video Processor
        :param llm_service: Service to generate descriptions using vision models
        """
        self.config = Config()
        self.llm = llm_service
        print("✓ Video Processor initialized (AI Vision enabled)")
    
    def process(self, filepath: str) -> Dict:
        """
        Process video file
        Returns: {
            'text': description_of_video_content,
            'chunks': [...],
            'metadata': {...},
            'frames': [...]
        }
        """
        start_time = time.time()
        
        print(f"\n{'='*70}")
        print(f"🎥 VIDEO PROCESSOR")
        print(f"{'='*70}")
        print(f"File: {Path(filepath).name}")
        
        result = {
            'text': '',
            'chunks': [],
            'metadata': {},
            'frames': [],
            'processing_time': 0
        }
        
        temp_frames = []
        
        try:
            # Check if cv2 is available
            if not CV2_AVAILABLE:
                result['text'] = "Video processing unavailable: opencv-python not installed."
                result['chunks'] = [{'chunk_index': 0, 'text': result['text'], 'page_number': 1, 'char_count': len(result['text']), 'section': 'Video'}]
                return result

            # Open video
            cap = cv2.VideoCapture(str(filepath))
            
            if not cap.isOpened():
                raise Exception("Could not open video file")
            
            # Get video properties
            fps = cap.get(cv2.CAP_PROP_FPS)
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            duration = frame_count / fps if fps > 0 else 0
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            
            result['metadata'] = {
                'fps': round(fps, 2),
                'frame_count': frame_count,
                'duration_seconds': round(duration, 2),
                'width': width,
                'height': height,
                'duration_formatted': f"{int(duration//60)}:{int(duration%60):02d}"
            }
            
            print(f"  Duration: {result['metadata']['duration_formatted']}")
            print(f"  Resolution: {width}x{height}")
            print(f"  FPS: {fps:.1f}")
            
            # 1. Extract Sample Frames (Max 5 frames for summary)
            num_samples = 5
            extracted_count = 0
            scene_descriptions = []
            
            print(" Extracting and analyzing keyframes...")
            
            if self.llm:
                # Calculate frame indices to sample evenly
                step = max(1, frame_count // num_samples)
                
                for i in range(0, frame_count, step):
                    if extracted_count >= num_samples:
                        break
                        
                    cap.set(cv2.CAP_PROP_POS_FRAMES, i)
                    ret, frame = cap.read()
                    
                    if not ret:
                        continue
                        
                    # Save temporary frame for AI analysis
                    temp_frame_path = f"temp_frame_{i}_{int(time.time())}.jpg"
                    cv2.imwrite(temp_frame_path, frame)
                    temp_frames.append(temp_frame_path)
                    
                    timestamp = i / fps if fps > 0 else 0
                    time_str = f"{int(timestamp//60)}:{int(timestamp%60):02d}"
                    
                    try:
                        # Use AI (Llava) to describe the frame
                        print(f"    - Analyzing frame at {time_str}...")
                        description = asyncio_run_wrapper(
                            self.llm.generate(
                                "Describe this scene briefly. Focus on action and setting.", 
                                images=[temp_frame_path], 
                                model="llava-phi3"
                            )
                        )
                    except Exception as e:
                        print(f"    ⚠️ AI Analysis failed for frame {i}: {e}")
                        description = "[Analysis Failed]"
                    
                    # Store result
                    scene_descriptions.append(f"[{time_str}] {description}")
                    
                    result['frames'].append({
                        'frame_number': i,
                        'timestamp': timestamp,
                        'timestamp_formatted': time_str,
                        'description': description
                    })
                    
                    extracted_count += 1
            else:
                print("  LLM Service not connected - Skipping AI analysis")
                scene_descriptions.append("No AI analysis available (LLM Service disconnected).")

            cap.release()
            
            # 2. Compile Text Summary
            video_summary = f"--- VIDEO ANALYSIS ---\n\n"
            video_summary += f"**Filename:** {Path(filepath).name}\n"
            video_summary += f"**Duration:** {result['metadata']['duration_formatted']}\n"
            video_summary += f"**Resolution:** {width}x{height} ({fps:.1f} fps)\n\n"
            video_summary += "**Scene Breakdown:**\n"
            video_summary += "\n".join(scene_descriptions)
            
            result['text'] = video_summary
            
            # Create single chunk with video info
            result['chunks'] = [{
                'chunk_index': 0,
                'text': video_summary,
                'section': 'Video Content',
                'char_count': len(video_summary)
            }]
            
            # Processing complete
            processing_time = time.time() - start_time
            result['processing_time'] = processing_time
            
            print(f"\n{'='*70}")
            print(f" VIDEO PROCESSING COMPLETE")
            print(f"{'='*70}")
            print(f"  Frames analyzed: {len(result['frames'])}")
            print(f"  Time: {processing_time:.1f}s")
            print(f"{'='*70}\n")
            
            return result
            
        except Exception as e:
            print(f"\n  Video Processing Error: {e}")
            import traceback
            traceback.print_exc()
            
            result['processing_time'] = time.time() - start_time
            result['error'] = str(e)
            return result
        finally:
            # Cleanup temp images
            for path in temp_frames:
                try:
                    if os.path.exists(path):
                        os.remove(path)
                except:
                    pass

# Helper to run async code in sync context if needed
def asyncio_run_wrapper(coroutine):
    import asyncio
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future = pool.submit(asyncio.run, coroutine)
                return future.result()
        else:
            return loop.run_until_complete(coroutine)
    except RuntimeError:
        return asyncio.run(coroutine)