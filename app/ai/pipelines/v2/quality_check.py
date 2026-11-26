import json
from urllib.parse import quote

from app.ai.pipelines.v2.config import v2_settings
from app.ai.pipelines.v2.errors import PipelineStageError
from app.ai.pipelines.v2.http_client import encode_image, post_json


class QualityCheck:
    async def inspect(self, image: bytes, room: dict, prompt: str) -> dict:
        if not v2_settings.gemini_token:
            raise PipelineStageError(
                "Gemini_TOKEN is required for the quality check."
            )
        url = (
            f"{v2_settings.gemini_api_url.rstrip('/')}/"
            f"{quote(v2_settings.gemini_model, safe='')}:generateContent"
        )
        response = await post_json(
            url,
            {
                "contents": [
                    {
                        "parts": [
                            {
                                "text": (
                                    "Review this redesigned room image for visible "
                                    "artifacts and consistency with the request. Return "
                                    "JSON only with boolean passes and an issues list. "
                                    f"Room: {json.dumps(room)}. Request: {prompt}"
                                ),
                            },
                            {
                                "inline_data": {
                                    "mime_type": "image/png",
                                    "data": encode_image(image),
                                }
                            },
                        ],
                    }
                ],
                "generationConfig": {"responseMimeType": "application/json"},
            },
            {"x-goog-api-key": v2_settings.gemini_token},
            "Gemini quality check",
        )
        try:
            content = response["candidates"][0]["content"]["parts"][0]["text"]
            result = json.loads(content)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise PipelineStageError(
                "Gemini returned invalid quality-check JSON."
            ) from exc
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("passes"), bool)
            or not isinstance(result.get("issues"), list)
        ):
            raise PipelineStageError(
                "Quality-check response must include boolean passes and list issues."
            )
        if not result["passes"]:
            raise PipelineStageError(
                f"Generated image did not pass quality checking: {result['issues']}"
            )
        return result
