import json

from app.ai.pipelines.v2.config import v2_settings
from app.ai.pipelines.v2.errors import PipelineStageError
from app.ai.pipelines.v2.http_client import image_data_url, post_json


class QualityCheck:
    async def inspect(self, image: bytes, room: dict, prompt: str) -> dict:
        if not v2_settings.openrouter_token:
            raise PipelineStageError(
                "OpenRouter_TOKEN is required for the quality check."
            )
        if not v2_settings.openrouter_quality_model:
            raise PipelineStageError(
                "QUALITY_VISION_MODEL is required for the quality check."
            )
        response = await post_json(
            v2_settings.openrouter_quality_api_url,
            {
                "model": v2_settings.openrouter_quality_model,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "Evaluate visual artifacts, layout coherence, and "
                                    "consistency with the request. Return JSON with keys "
                                    "quality_score (0-100), issues (list), passes "
                                    "(boolean). Room: "
                                    f"{json.dumps(room)}. Request: {prompt}"
                                ),
                            },
                            {
                                "type": "image_url",
                                "image_url": {"url": image_data_url(image, "image/png")},
                            },
                        ],
                    }
                ],
                "response_format": {"type": "json_object"},
            },
            {"Authorization": f"Bearer {v2_settings.openrouter_token}"},
            "OpenRouter quality check",
        )
        try:
            result = json.loads(response["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise PipelineStageError(
                "OpenRouter returned invalid quality-check JSON."
            ) from exc
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("passes"), bool)
            or not isinstance(result.get("issues"), list)
        ):
            raise PipelineStageError(
                "Quality-check response must include boolean passes and list issues."
            )
        if result.get("passes") is False:
            raise PipelineStageError(
                f"Generated image did not pass quality checking: {result.get('issues', [])}"
            )
        return result
