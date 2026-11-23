from app.ai.pipelines.v2.config import v2_settings
from app.ai.pipelines.v2.errors import PipelineStageError
from app.ai.pipelines.v2.http_client import post_json


class PromptIntelligence:
    async def enhance(self, prompt: str, negative_prompt: str | None = None) -> str:
        if not v2_settings.groq_token:
            raise PipelineStageError(
                "Groq_TOKEN is required for prompt intelligence."
            )
        request = {
            "model": v2_settings.groq_model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Rewrite the request as a concise, practical interior redesign "
                        "instruction. Preserve the user's intent. Return only the "
                        "instruction."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Request: {prompt}\nAvoid: {negative_prompt}"
                        if negative_prompt
                        else prompt
                    ),
                },
            ],
            "temperature": 0.3,
        }
        response = await post_json(
            v2_settings.groq_api_url,
            request,
            {"Authorization": f"Bearer {v2_settings.groq_token}"},
            "Groq prompt intelligence",
        )
        try:
            enhanced = response["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise PipelineStageError("Groq returned an invalid prompt response.") from exc
        if not enhanced:
            raise PipelineStageError("Groq returned an empty enhanced prompt.")
        return enhanced
