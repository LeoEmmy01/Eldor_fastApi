from app.ai.pipelines.v2.config import v2_settings
from app.ai.pipelines.v2.errors import PipelineStageError
from app.ai.pipelines.v2.http_client import post_image_json, required_api


class FluxGeneration:
    async def generate(self, prompt: str, room: dict) -> bytes:
        endpoint, headers = required_api(
            v2_settings.flux_api_url,
            v2_settings.flux_token,
            "Flux generation",
        )
        if not v2_settings.flux_model:
            raise PipelineStageError("FLUX_MODEL is not configured.")
        return await post_image_json(
            endpoint,
            {
                "model": v2_settings.flux_model,
                "prompt": f"{prompt}\nRoom context: {room}",
            },
            headers,
            "Flux generation",
        )
