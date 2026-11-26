import asyncio
import io
import uuid
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from app.ai.pipelines.v2.openrouter_image_generation import OpenRouterImageGeneration
from app.ai.pipelines.v2.prompt_intelligence import PromptIntelligence
from app.ai.pipelines.v2.quality_check import QualityCheck
from app.ai.pipelines.v2.room_understanding import RoomUnderstanding
from app.core.config import settings


class AIPipelineV2:
    """Orchestrates the independent, non-Hugging-Face V2 stage modules."""

    async def run(
        self,
        image_path: str | None,
        prompt: str,
        user_id: str,
        set_stage: Callable[[str], Any],
        negative_prompt: str | None = None,
        room_type: str | None = None,
        style: str | None = None,
    ) -> dict[str, Any]:
        set_stage("room_understanding")
        if image_path:
            source = Path(image_path)
            if not source.is_file():
                raise FileNotFoundError(
                    "The project's uploaded source image was not found."
                )
            with Image.open(source) as image:
                source_bytes = await asyncio.to_thread(
                    self._encode_image, image.copy()
                )
            room = await RoomUnderstanding().analyze(source_bytes)
        else:
            room = {
                "room_type": room_type or "interior space",
                "style": style or "user requested",
                "layout": "Create a new, practical room layout.",
                "furniture": [],
                "lighting": "Design a cohesive lighting plan.",
                "dominant_colors": [],
            }

        set_stage("prompt_intelligence")
        enhanced_prompt = await PromptIntelligence().enhance(
            prompt,
            room,
            negative_prompt,
        )

        set_stage("image_generation")
        generated_bytes = await OpenRouterImageGeneration().generate(enhanced_prompt)
        generated_bytes = await asyncio.to_thread(
            self._normalize_generated_image, generated_bytes
        )

        set_stage("quality_check")
        await QualityCheck().inspect(generated_bytes, room, enhanced_prompt)

        output_path = (
            Path(settings.LOCAL_STORAGE_PATH)
            / "generations"
            / str(user_id)
            / f"{uuid.uuid4().hex}.png"
        )
        await asyncio.to_thread(self._save_image, generated_bytes, output_path)
        return {
            "success": True,
            "output_url": f"{settings.API_V1_STR}/files/{output_path.name}?kind=generations",
            "pipeline": "v2",
        }

    @staticmethod
    def _encode_image(image: Image.Image) -> bytes:
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, format="JPEG", quality=90)
        return buffer.getvalue()

    @staticmethod
    def _normalize_generated_image(image_bytes: bytes) -> bytes:
        buffer = io.BytesIO()
        with Image.open(io.BytesIO(image_bytes)) as image:
            image.convert("RGB").save(buffer, format="PNG")
        return buffer.getvalue()

    @staticmethod
    def _save_image(image_bytes: bytes, output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(io.BytesIO(image_bytes)) as image:
            image.convert("RGB").save(output_path, format="PNG")
