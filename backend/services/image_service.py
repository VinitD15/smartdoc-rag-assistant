import os
import uuid
import time
import logging
import requests
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
from typing import List, Dict
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

# Base URL for absolute image paths 
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")

# Style mappings 

STYLE_PROMPTS = {
    "realistic":   "photorealistic, 8k uhd, DSLR, natural lighting, highly detailed",
    "anime":       "anime style, cel shaded, vibrant colors, studio ghibli, detailed linework",
    "digital-art": "digital art, concept art, vivid colors, trending on artstation, sharp details",
    "cinematic":   "cinematic photography, anamorphic lens, film grain, dramatic lighting, movie still",
}

STYLE_NEGATIVE = {
    "realistic":   "cartoon, anime, painting, drawing, blur, low quality, watermark",
    "anime":       "realistic, photo, 3d render, low quality, bad anatomy, watermark",
    "digital-art": "photo, realistic, blurry, amateur, low resolution, watermark",
    "cinematic":   "cartoon, anime, oversaturated, low quality, amateur, watermark",
}

# Prodia models — must match https://api.prodia.com/v1/sd/models
PRODIA_MODEL = {
    "realistic":   "realisticVisionV51_v51VAE.safetensors",
    "anime":       "anythingV5_PrtRE.safetensors",
    "digital-art": "dreamshaper_8.safetensors",
    "cinematic":   "deliberate_v2.safetensors",
}


class ImageService:
    def __init__(self):
        self.output_dir = Path("static") / "images"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.hf_token = os.getenv("HF_TOKEN", "")
        logger.info("✓ ImageService ready  (Pollinations.ai primary)")
        logger.info(f"  Image base URL: {API_BASE_URL}")


    # HELPERS


    def _abs_url(self, relative_path: str) -> str:
        """
        Convert /static/images/xxx.jpg  →  http://localhost:8000/static/images/xxx.jpg
        This is the core fix for the broken-image problem.
        """
        return f"{API_BASE_URL}{relative_path}"

    def _build_prompt(self, user_prompt: str, style: str) -> str:
        suffix  = STYLE_PROMPTS.get(style, "")
        cleaned = user_prompt.strip().rstrip(".,;")
        return f"{cleaned}, {suffix}" if suffix else cleaned

    def _save_image_bytes(self, response: requests.Response, provider: str) -> dict:
        """
        Validate that `response` is actually an image, save it, return result dict.
        Prevents saving JSON error bodies as .jpg files.
        """
        content_type = response.headers.get("content-type", "")
        if "image" not in content_type:
            return {
                "success": False, "url": None,
                "error": f"{provider} returned non-image content-type: {content_type}",
            }

        filename  = f"img_{uuid.uuid4().hex[:12]}.jpg"
        save_path = self.output_dir / filename

        with open(save_path, "wb") as f:
            if hasattr(response, "iter_content"):
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            else:
                f.write(response.content)

        file_size = save_path.stat().st_size
        if file_size < 2000:          # anything < 2KB is definitely not a real image
            save_path.unlink(missing_ok=True)
            return {"success": False, "url": None, "error": f"{provider} returned empty/corrupt image ({file_size}B)"}

        relative  = f"/static/images/{filename}"
        image_url = self._abs_url(relative)
        logger.info(f"✅ {provider} OK  {file_size // 1024}KB → {image_url}")
        return {"success": True, "url": image_url, "provider": provider.lower().replace(" ", "_"), "error": None}


    # PUBLIC API
 

    def generate(self, prompt: str, style: str = "realistic") -> dict:
        """
        Main sync entry point.
        Returns: { success, url (ABSOLUTE), optimized_prompt, provider, error }
        ✅ PRIORITY: HuggingFace (FLUX.1-schnell) → Prodia → Pollinations (fallback)
        """
        if not prompt or not prompt.strip():
            return {"success": False, "url": None, "optimized_prompt": "", "error": "Prompt cannot be empty"}

        style       = style if style in STYLE_PROMPTS else "realistic"
        full_prompt = self._build_prompt(prompt, style)
        negative    = STYLE_NEGATIVE.get(style, "")

        logger.info(f" Generating  style={style}")
        logger.info(f"   Prompt: {full_prompt[:80]}…")

        # Provider 1: HuggingFace (PRIORITY — FLUX.1-schnell is reliable)
        if self.hf_token:
            result = self._huggingface(full_prompt)
            if result["success"]:
                result["optimized_prompt"] = full_prompt
                return result
            logger.warning(f"⚠  HuggingFace failed: {result['error']} → trying Prodia…")
        else:
            logger.warning("   HF_TOKEN not set — trying Prodia…")

        # Provider 2: Prodia (free, no key)
        result = self._prodia(full_prompt, negative, style)
        if result["success"]:
            result["optimized_prompt"] = full_prompt
            return result

        logger.warning(f"  Prodia failed → trying Pollinations (fallback)…")

        # Provider 3: Pollinations (3 retries, fallback)
        result = self._pollinations_with_retry(full_prompt, negative, retries=3)
        if result["success"]:
            result["optimized_prompt"] = full_prompt
            return result

        return {
            "success":          False,
            "url":              None,
            "optimized_prompt": full_prompt,
            "error":            "All image providers failed. Please try again later.",
        }

    async def generate_image(
        self,
        prompt:            str,
        style:             str  = "realistic",
        model:             str  = "flux",
        count:             int  = 1,
        skip_pollinations: bool = False,
    ) -> dict:

        import asyncio

        if skip_pollinations:
            # Jump straight to Prodia → HF, skip redundant Pollinations retries
            result = await asyncio.to_thread(self._generate_without_pollinations, prompt, style)
        else:
            result = await asyncio.to_thread(self.generate, prompt, style)

        images = []
        if result.get("success") and result.get("url"):
            images = [{"url": result["url"], "provider": result.get("provider", "image_service")}]

        return {
            "success":          result.get("success", False),
            "images":           images,
            "provider":         result.get("provider", "none"),
            "optimized_prompt": result.get("optimized_prompt", prompt),
            "error":            result.get("error"),
        }

    def _generate_without_pollinations(self, prompt: str, style: str) -> dict:
        """Used when main.py already tried Pollinations — goes direct to HF/Prodia (PRIORITY: HF)."""
        style       = style if style in STYLE_PROMPTS else "realistic"
        full_prompt = self._build_prompt(prompt, style)
        negative    = STYLE_NEGATIVE.get(style, "")

        # Provider 1: HuggingFace (PRIORITY)
        if self.hf_token:
            result = self._huggingface(full_prompt)
            if result["success"]:
                result["optimized_prompt"] = full_prompt
                return result
            logger.warning(f"⚠  HuggingFace failed: {result['error']} → trying Prodia…")
        else:
            logger.warning("   HF_TOKEN not set — trying Prodia…")

        # Provider 2: Prodia (fallback)
        result = self._prodia(full_prompt, negative, style)
        if result["success"]:
            result["optimized_prompt"] = full_prompt
            return result

        return {
            "success":          False,
            "url":              None,
            "optimized_prompt": full_prompt,
            "error":            "HuggingFace and Prodia both failed.",
        }

    async def web_search(self, query: str, max_results: int = 12) -> dict:
        """
        Returns Pollinations.ai image URLs for the query.
        """
        if not query or not query.strip():
            return {"success": False, "images": [], "provider": "none", "error": "Empty query"}

        images    = []
        count     = min(max_results, 8)
        base_seed = int(time.time()) % 90000

        for i in range(count):
            seed    = (base_seed + i * 1337) % 99999
            encoded = quote(query.strip(), safe="")
            url     = (
                f"https://image.pollinations.ai/prompt/{encoded}"
                f"?model=flux&width=768&height=768&seed={seed}&nologo=true&enhance=true"
            )
            images.append({"url": url, "provider": "pollinations_ai"})

        logger.info(f"🔍 web_search: '{query}' → {len(images)} URLs")
        return {"success": True, "images": images, "provider": "pollinations_ai"}

    def list_generated_images(self, limit: int = 100) -> List[Dict]:
        """Return metadata for all generated images, newest first."""
        images = []
        try:
            files = sorted(
                self.output_dir.glob("img_*.jpg"),
                key     = lambda p: p.stat().st_mtime,
                reverse = True,
            )
            for img_path in files[:limit]:
                stat = img_path.stat()
                images.append({
                    "url":        self._abs_url(f"/static/images/{img_path.name}"),
                    "filename":   img_path.name,
                    "size_kb":    round(stat.st_size / 1024, 1),
                    "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                })
        except Exception as e:
            logger.error(f"list_generated_images error: {e}")
        return images

    def delete_image(self, filename: str) -> bool:
        safe_name = Path(filename).name
        img_path  = self.output_dir / safe_name
        if img_path.exists() and img_path.is_file():
            try:
                img_path.unlink()
                logger.info(f"🗑️  Deleted: {safe_name}")
                return True
            except Exception as e:
                logger.error(f"delete_image error: {e}")
        return False

    def get_stats(self) -> dict:
        try:
            files      = list(self.output_dir.glob("img_*.jpg"))
            total_size = sum(f.stat().st_size for f in files)
            return {
                "total_images":  len(files),
                "total_size_mb": round(total_size / (1024 * 1024), 2),
                "output_dir":    str(self.output_dir),
                "base_url":      API_BASE_URL,
                "providers": {
                    "primary":   "pollinations_ai  (retries=3)",
                    "secondary": "prodia           (free, no key)",
                    "fallback":  "huggingface" if self.hf_token else "disabled (set HF_TOKEN in .env)",
                },
            }
        except Exception as e:
            return {"total_images": 0, "total_size_mb": 0.0, "error": str(e)}

    # PROVIDER 2 — Pollinations.ai


    def _pollinations_with_retry(self, prompt: str, negative: str, retries: int = 3) -> dict:
        last_error = "unknown"
        for attempt in range(1, retries + 1):
            if attempt > 1:
                wait = 2 ** (attempt - 1)
                logger.info(f"   Retry {attempt}/{retries} in {wait}s…")
                time.sleep(wait)

            result = self._pollinations_once(prompt, negative)
            if result["success"]:
                return result

            last_error  = result["error"]
            status_code = result.get("status_code", 0)

            # Don't retry permanent client errors (except 429 rate-limit)
            if isinstance(status_code, int) and 400 <= status_code < 500 and status_code != 429:
                logger.warning(f"   Pollinations {status_code} — not retrying")
                break

            logger.warning(f"   Attempt {attempt} failed: {last_error}")

        return {"success": False, "url": None, "error": last_error}

    def _pollinations_once(self, prompt: str, negative: str) -> dict:
        try:
            seed           = int(time.time() * 1000) % 99999
            encoded_prompt = quote(prompt, safe="")
            url            = f"https://image.pollinations.ai/prompt/{encoded_prompt}"

            params = {
                "model":   "flux",
                "width":   1024,
                "height":  1024,
                "seed":    seed,
                "nologo":  "true",
                "enhance": "true",
                "safe":    "false",
            }
            if negative:
                params["negative"] = negative

            logger.info(f"   → Pollinations.ai  seed={seed}")
            resp = requests.get(url, params=params, timeout=90, stream=True)

            if resp.status_code != 200:
                return {"success": False, "url": None, "status_code": resp.status_code,
                        "error": f"Pollinations HTTP {resp.status_code}"}

            return self._save_image_bytes(resp, "Pollinations.ai")

        except requests.Timeout:
            return {"success": False, "url": None, "error": "Pollinations timed out (90s)"}
        except Exception as e:
            return {"success": False, "url": None, "error": str(e)}

    # PROVIDER 2 — Prodia.com  (✅ FIXED endpoint)
  

    def _prodia(self, prompt: str, negative: str, style: str) -> dict:

        try:
            model = PRODIA_MODEL.get(style, "dreamshaper_8.safetensors")
            logger.info(f"   → Prodia  model={model}")

            # Step 1: Submit
            submit_resp = requests.post(
                "https://api.prodia.com/v1/sd/generate",   # ✅ FIXED URL
                headers = {
                    "accept":       "application/json",
                    "content-type": "application/json",
                },
                json = {
                    "model":           model,
                    "prompt":          prompt,
                    "negative_prompt": negative,
                    "steps":           25,
                    "cfg_scale":       7,
                    "width":           1024,
                    "height":          1024,
                    "sampler":         "DPM++ 2M Karras",
                    "seed":            int(time.time()) % 99999,
                },
                timeout = 30,
            )

            if submit_resp.status_code not in (200, 201):
                logger.error(f"   Prodia submit {submit_resp.status_code}: {submit_resp.text[:120]}")
                return {"success": False, "url": None,
                        "error": f"Prodia submit HTTP {submit_resp.status_code}"}

            job_id = submit_resp.json().get("job")
            if not job_id:
                return {"success": False, "url": None, "error": "Prodia returned no job ID"}

            logger.info(f"   Prodia job: {job_id}")

            # Step 2: Poll
            deadline         = time.time() + 90
            image_url_remote = None

            while time.time() < deadline:
                time.sleep(3)
                poll_resp = requests.get(
                    f"https://api.prodia.com/v1/job/{job_id}",
                    headers = {"accept": "application/json"},
                    timeout = 15,
                )
                if poll_resp.status_code != 200:
                    continue

                data       = poll_resp.json()
                job_status = data.get("status", "")

                if job_status == "succeeded":
                    image_url_remote = data.get("imageUrl") or f"https://images.prodia.com/{job_id}.png"
                    break
                elif job_status == "failed":
                    return {"success": False, "url": None, "error": "Prodia job failed"}

                logger.info(f"   Prodia: {job_status}…")

            if not image_url_remote:
                return {"success": False, "url": None, "error": "Prodia timed out"}

            # Step 3: Download
            img_resp = requests.get(image_url_remote, timeout=30, stream=True)
            if img_resp.status_code != 200:
                return {"success": False, "url": None,
                        "error": f"Prodia download HTTP {img_resp.status_code}"}

            return self._save_image_bytes(img_resp, "Prodia")

        except requests.Timeout:
            return {"success": False, "url": None, "error": "Prodia timed out"}
        except Exception as e:
            logger.error(f"   Prodia error: {e}")
            return {"success": False, "url": None, "error": str(e)}

    # PROVIDER 1 — HuggingFace  


    def _huggingface(self, prompt: str) -> dict:
        
        try:
            HF_MODEL = "black-forest-labs/FLUX.1-schnell"
            api_url  = f"https://router.huggingface.co/hf-inference/models/{HF_MODEL}"

            headers = {
                "Authorization": f"Bearer {self.hf_token}",
                "Content-Type":  "application/json",
            }
            payload = {
                "inputs": prompt,
                "parameters": {
                    "width":               1024,
                    "height":              1024,
                    "num_inference_steps": 4,
                    "guidance_scale":      0,
                },
            }

            logger.info(f"   → HuggingFace  {HF_MODEL}")
            resp = requests.post(api_url, headers=headers, json=payload, timeout=90)

            # Cold start — model still loading
            if resp.status_code == 503:
                try:
                    wait = resp.json().get("estimated_time", 20)
                except Exception:
                    wait = 20
                logger.info(f"   HF loading, waiting {min(wait, 30):.0f}s…")
                time.sleep(min(wait, 30))
                resp = requests.post(api_url, headers=headers, json=payload, timeout=90)

            if resp.status_code != 200:
                logger.error(f"   HF HTTP {resp.status_code}: {resp.text[:150]}")
                return {"success": False, "url": None,
                        "error": f"HuggingFace HTTP {resp.status_code}"}

            # Validate content-type BEFORE saving
            return self._save_image_bytes(resp, "HuggingFace")

        except requests.Timeout:
            return {"success": False, "url": None, "error": "HuggingFace timed out (90s)"}
        except Exception as e:
            logger.error(f"   HuggingFace error: {e}")
            return {"success": False, "url": None, "error": str(e)}