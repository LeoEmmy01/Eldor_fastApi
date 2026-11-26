import json
from urllib.parse import quote

from app.ai.pipelines.v2.config import v2_settings
from app.ai.pipelines.v2.errors import PipelineStageError
from app.ai.pipelines.v2.http_client import encode_image, post_json


class RoomUnderstanding:
    async def analyze(self, image: bytes) -> dict:
        if not v2_settings.gemini_token:
            raise PipelineStageError(
                "Gemini_TOKEN is required for room understanding."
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
                                "inline_data": {
                                    "mime_type": "image/jpeg",
                                    "data": encode_image(image),
                                }
                            },
                            {
                                "text": (
                                    "Analyze this room photo. Return JSON only with "
                                    "room_type, layout, furniture, lighting, and "
                                    "dominant_colors. Keep observations concise."
                                )
                            },
                        ]
                    }
                ],
                "generationConfig": {"responseMimeType": "application/json"},
            },
            {"x-goog-api-key": v2_settings.gemini_token},
            "Gemini room understanding",
        )
        try:
            text = response["candidates"][0]["content"]["parts"][0]["text"]
            result = json.loads(text)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise PipelineStageError(
                "Gemini returned invalid room-understanding JSON."
            ) from exc
        if not isinstance(result, dict):
            raise PipelineStageError("Gemini room analysis must be a JSON object.")
        return result
