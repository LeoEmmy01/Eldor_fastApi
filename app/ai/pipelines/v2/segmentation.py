from app.ai.pipelines.v2.config import v2_settings
from app.ai.pipelines.v2.http_client import (
    encode_image,
    post_image_json,
    required_api,
)


class Segmentation:
    async def segment(self, image: bytes, detections: list[dict]) -> bytes:
        endpoint, headers = required_api(
            v2_settings.sam2_api_url,
            v2_settings.sam2_token,
            "SAM 2 segmentation",
        )
        return await post_image_json(
            endpoint,
            {
                "image": encode_image(image),
                "boxes": [item.get("box") for item in detections if item.get("box")],
            },
            headers,
            "SAM 2 segmentation",
            field="mask",
        )
