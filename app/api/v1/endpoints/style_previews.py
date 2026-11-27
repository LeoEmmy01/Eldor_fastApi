import asyncio
import logging
import os
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from PIL import Image, ImageOps

from app.ai.pipelines.model_f_upscale import ImageUpscalePipeline
from app.ai.pipelines.v2.openrouter_image_generation import OpenRouterImageGeneration
from app.core.config import settings
from app.core.security import get_current_user
from app.models.user import User

router = APIRouter()
logger = logging.getLogger(__name__)

_STYLE_PROMPTS = {
    "modern": "modern, refined contemporary interior design",
    "scandinavian": "Scandinavian interior design with pale woods and soft natural light",
    "japandi": "Japandi interior design blending Japanese restraint and Nordic warmth",
    "boho": "bohemian interior design with layered natural materials and collected decor",
    "minimalist": "minimalist interior design with calm forms and uncluttered space",
    "industrial": "industrial interior design with honest concrete, steel, and warm wood",
    "luxury": "luxury interior design with elegant finishes and rich, balanced materials",
}
_preview_locks: dict[str, asyncio.Lock] = {}
_generation_slots = asyncio.Semaphore(2)
_FOUR_K_SIZE = (3840, 2160)
_THUMBNAIL_SIZE = (640, 360)


@router.get(
    "/style-previews/{style}",
    summary="Get an AI-generated 4K style preview",
)
async def get_style_preview(
    style: str,
    size: Literal["thumbnail", "4k"] = "thumbnail",
    current_user: User = Depends(get_current_user),
):
    style_key = style.strip().lower()
    style_description = _STYLE_PROMPTS.get(style_key)
    if style_description is None:
        raise HTTPException(status_code=404, detail="Design style not found.")

    preview_dir = Path(settings.LOCAL_STORAGE_PATH).resolve() / "style_previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    full_path = preview_dir / f"{style_key}.jpg"
    thumbnail_path = preview_dir / f"{style_key}_thumbnail.jpg"

    if not full_path.is_file():
        lock = _preview_locks.setdefault(style_key, asyncio.Lock())
        async with lock:
            if not full_path.is_file():
                async with _generation_slots:
                    await _generate_style_preview(
                        style_key,
                        style_description,
                        preview_dir,
                        full_path,
                    )

    if not thumbnail_path.is_file():
        _create_thumbnail(full_path, thumbnail_path)

    path = full_path if size == "4k" else thumbnail_path
    return FileResponse(
        path,
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


async def _generate_style_preview(
    style_key: str,
    style_description: str,
    preview_dir: Path,
    full_path: Path,
) -> None:
    prompt = (
        "Ultra-photorealistic interior architecture photograph for a design "
        f"style showcase: {style_description}. Show a finished, inviting living "
        "room with realistic proportions, natural materials, professional "
        "architectural photography, wide 16:9 composition, crisp fine detail, "
        "no text, no watermark."
    )
    try:
        generated = await OpenRouterImageGeneration().generate(
            prompt,
            aspect_ratio="16:9",
        )
        with tempfile.TemporaryDirectory(dir=preview_dir) as work_dir:
            source_path = Path(work_dir) / f"{style_key}.png"
            source_path.write_bytes(generated)
            result = await ImageUpscalePipeline().upscale_image(
                str(source_path),
                scale_factor=4,
            )
            if not result.get("success"):
                raise RuntimeError(
                    result.get("error", "The 4K image upscaler failed.")
                )

            upscaled_path = Path(result["upscaled_url"])
            if not upscaled_path.is_file():
                raise RuntimeError("The upscaler returned no image file.")
            temporary_output = Path(work_dir) / "preview.jpg"
            with Image.open(upscaled_path) as image:
                if image.width < _FOUR_K_SIZE[0] or image.height < _FOUR_K_SIZE[1]:
                    raise RuntimeError(
                        "The upscaler output was smaller than 3840x2160 pixels."
                    )
                ImageOps.fit(
                    image.convert("RGB"),
                    _FOUR_K_SIZE,
                    method=Image.Resampling.LANCZOS,
                ).save(temporary_output, format="JPEG", quality=94, optimize=True)
            os.replace(temporary_output, full_path)
    except Exception as exc:
        logger.exception("Could not generate the %s 4K style preview.", style_key)
        raise HTTPException(
            status_code=502,
            detail=f"Could not generate the {style_key} 4K preview: {exc}",
        ) from exc


def _create_thumbnail(full_path: Path, thumbnail_path: Path) -> None:
    temporary_path = thumbnail_path.with_suffix(".tmp.jpg")
    try:
        with Image.open(full_path) as image:
            ImageOps.fit(
                image.convert("RGB"),
                _THUMBNAIL_SIZE,
                method=Image.Resampling.LANCZOS,
            ).save(temporary_path, format="JPEG", quality=84, optimize=True)
        os.replace(temporary_path, thumbnail_path)
    finally:
        temporary_path.unlink(missing_ok=True)
