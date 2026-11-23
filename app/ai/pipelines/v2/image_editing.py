from app.ai.pipelines.v2.config import v2_settings
from app.ai.pipelines.v2.http_client import (
    encode_image,
    post_image_json,
    required_api,
)


class ImageEditing:
    async def inpaint(
        self,
        image: bytes,
        mask: bytes,
        depth_map: bytes,
        prompt: str,
        detections: list[dict],
    ) -> bytes:
        endpoint, headers = required_api(
            v2_settings.inpainting_api_url,
            v2_settings.inpainting_token,
            "Image inpainting",
        )
        return await post_image_json(
            endpoint,
            {
                "image": encode_image(image),
                "mask": encode_image(mask),
                "depth_map": encode_image(depth_map),
                "prompt": prompt,
                "objects": detections,
            },
            headers,
            "Image inpainting",
        )
