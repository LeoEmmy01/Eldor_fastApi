from app.ai.pipelines.v2.config import v2_settings
from app.ai.pipelines.v2.errors import PipelineStageError
from app.ai.pipelines.v2.http_client import post_json


class PromptIntelligence:
    async def enhance(
        self,
        prompt: str,
        room_analysis: dict,
        negative_prompt: str | None = None,
    ) -> str:
        if not v2_settings.groq_token:
            raise PipelineStageError("Groq_TOKEN is required for prompt refinement.")
        request = {
            "model": v2_settings.groq_model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Create a concise, detailed image-generation prompt for an "
                        "interior design. Preserve an existing room layout when room "
                        "analysis provides one; otherwise create a coherent new room "
                        "based on the user's preferences. Return only the final prompt."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"User request: {prompt}\n"
                        f"Room analysis: {room_analysis}\n"
                        f"Avoid: {negative_prompt or 'unspecified'}"
                    ),
                },
            ],
            "temperature": 0.3,
        }
        response = await post_json(
            v2_settings.groq_api_url,
            request,
            {
                "Authorization": f"Bearer {v2_settings.groq_token}",
                "User-Agent": "EldorSketch/1.0",
            },
            "Groq prompt refinement",
        )
        try:
            enhanced = response["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise PipelineStageError(
                "Groq returned an invalid prompt response."
            ) from exc
        if not enhanced:
            raise PipelineStageError("Groq returned an empty enhanced prompt.")
        return enhanced
