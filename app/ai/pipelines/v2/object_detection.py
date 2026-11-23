from app.ai.pipelines.v2.config import v2_settings
from app.ai.pipelines.v2.errors import PipelineStageError
from app.ai.pipelines.v2.http_client import encode_image, post_json, required_api


class ObjectDetection:
    async def detect(self, image: bytes) -> list[dict]:
        endpoint, headers = required_api(
            v2_settings.object_detection_api_url,
            v2_settings.grounding_dino_token,
            "Grounding DINO object detection",
        )
        if not v2_settings.object_detection_model:
            raise PipelineStageError(
                "GROUNDING_DINO_MODEL is required for object detection."
            )
        response = await post_json(
            endpoint,
            {
                "model": v2_settings.object_detection_model,
                "image": encode_image(image),
                "query": (
                    "Detect visible furniture and major room objects. Return "
                    "normalized bounding boxes from 0 to 1."
                ),
            },
            headers,
            "Grounding DINO object detection",
        )
        try:
            objects = response["objects"]
        except (KeyError, TypeError) as exc:
            raise PipelineStageError(
                "Grounding DINO response is missing its objects list."
            ) from exc
        if not isinstance(objects, list) or not all(
            isinstance(item, dict) for item in objects
        ):
            raise PipelineStageError(
                "Grounding DINO detections must be a list of objects."
            )
        return objects
