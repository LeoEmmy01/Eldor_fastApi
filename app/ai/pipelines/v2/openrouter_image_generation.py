import base64

from app.ai.pipelines.v2.config import v2_settings
from app.ai.pipelines.v2.errors import PipelineStageError
from app.ai.pipelines.v2.http_client import post_json


class OpenRouterImageGeneration:
    async def generate(self, prompt: str, aspect_ratio: str = "4:3") -> bytes:
        if not v2_settings.openrouter_token:
            raise PipelineStageError(
                "OpenRouter_TOKEN is required for image generation."
            )
        response = await post_json(
            v2_settings.openrouter_image_api_url,
            {
                "model": v2_settings.openrouter_image_model,
                "prompt": prompt,
                "response_format": "b64_json",
                "n": 1,
                "aspect_ratio": aspect_ratio,
            },
            {"Authorization": f"Bearer {v2_settings.openrouter_token}"},
            "OpenRouter image generation",
        )
        try:
            image_data = response["data"][0]["b64_json"]
            image = base64.b64decode(image_data, validate=True)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise PipelineStageError(
                "OpenRouter returned no valid base64 generated image."
            ) from exc
        if not image.startswith((b"\x89PNG", b"\xff\xd8", b"RIFF")):
            raise PipelineStageError(
                "OpenRouter returned an unsupported image format."
            )
        return image
