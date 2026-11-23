from app.ai.pipelines.v2.config import v2_settings
from app.ai.pipelines.v2.http_client import (
    encode_image,
    post_image_json,
    required_api,
)


class DepthEstimation:
    async def estimate(self, image: bytes) -> bytes:
        endpoint, headers = required_api(
            v2_settings.depth_anything_api_url,
            v2_settings.depth_anything_token,
            "Depth Anything",
        )
        return await post_image_json(
            endpoint,
            {"image": encode_image(image)},
            headers,
            "Depth Anything",
        )
