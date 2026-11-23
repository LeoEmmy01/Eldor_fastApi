import asyncio
import io
import uuid
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from app.ai.pipelines.v2.depth_estimation import DepthEstimation
from app.ai.pipelines.v2.flux_generation import FluxGeneration
from app.ai.pipelines.v2.image_editing import ImageEditing
from app.ai.pipelines.v2.object_detection import ObjectDetection
from app.ai.pipelines.v2.prompt_intelligence import PromptIntelligence
from app.ai.pipelines.v2.quality_check import QualityCheck
from app.ai.pipelines.v2.room_understanding import RoomUnderstanding
from app.ai.pipelines.v2.segmentation import Segmentation
from app.ai.pipelines.v2.upscaling import Upscaling
from app.core.config import settings


class AIPipelineV2:
    """Orchestrates the independent, non-Hugging-Face V2 stage modules."""

    async def run(
        self,
        image_path: str,
        prompt: str,
        user_id: str,
        set_stage: Callable[[str], Any],
        negative_prompt: str | None = None,
    ) -> dict[str, Any]:
        source = Path(image_path)
        if not source.is_file():
            raise FileNotFoundError("The project's uploaded source image was not found.")

        with Image.open(source) as image:
            source_bytes = await asyncio.to_thread(self._encode_image, image.copy())

        set_stage("prompt_intelligence")
        enhanced_prompt = await PromptIntelligence().enhance(prompt, negative_prompt)

        set_stage("room_understanding")
        room = await RoomUnderstanding().analyze(source_bytes)

        set_stage("object_detection")
        detections = await ObjectDetection().detect(source_bytes)

        set_stage("segmentation")
        mask_bytes = await Segmentation().segment(source_bytes, detections)

        set_stage("depth_estimation")
        depth_map_bytes = await DepthEstimation().estimate(source_bytes)

        set_stage("image_generation")
        generated_bytes = await FluxGeneration().generate(enhanced_prompt, room)

        set_stage("inpainting")
        edited_bytes = await ImageEditing().inpaint(
            generated_bytes,
            mask_bytes,
            depth_map_bytes,
            enhanced_prompt,
            detections,
        )

        set_stage("upscaling")
        upscaled_bytes = await Upscaling().upscale(edited_bytes)

        set_stage("quality_check")
        await QualityCheck().inspect(upscaled_bytes, room, enhanced_prompt)

        output_path = (
            Path(settings.LOCAL_STORAGE_PATH)
            / "generations"
            / str(user_id)
            / f"{uuid.uuid4().hex}.png"
        )
        await asyncio.to_thread(self._save_image, upscaled_bytes, output_path)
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
    def _save_image(image_bytes: bytes, output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(io.BytesIO(image_bytes)) as image:
            image.convert("RGB").save(output_path, format="PNG")
