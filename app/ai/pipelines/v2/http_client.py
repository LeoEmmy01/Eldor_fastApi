import asyncio
import base64
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.ai.pipelines.v2.errors import PipelineStageError


async def post_bytes(
    url: str,
    body: bytes,
    headers: dict[str, str],
    stage: str,
) -> bytes:
    def send() -> bytes:
        request = Request(url, data=body, headers=headers, method="POST")
        try:
            with urlopen(request, timeout=180) as response:
                return response.read()
        except HTTPError as exc:
            detail = exc.read(1000).decode("utf-8", errors="replace")
            raise PipelineStageError(
                f"{stage} API returned HTTP {exc.code}: {detail}"
            ) from exc
        except URLError as exc:
            raise PipelineStageError(
                f"{stage} API request failed: {exc.reason}"
            ) from exc

    return await asyncio.to_thread(send)


async def post_json(
    url: str,
    payload: dict,
    headers: dict[str, str],
    stage: str,
) -> dict:
    body = json.dumps(payload).encode("utf-8")
    response = await post_bytes(
        url,
        body,
        {"Content-Type": "application/json", **headers},
        stage,
    )
    try:
        result = json.loads(response)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PipelineStageError(f"{stage} returned invalid JSON.") from exc
    if not isinstance(result, dict):
        raise PipelineStageError(f"{stage} response must be a JSON object.")
    return result


def image_data_url(image: bytes, mime_type: str = "image/jpeg") -> str:
    encoded = base64.b64encode(image).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def encode_image(image: bytes) -> str:
    return base64.b64encode(image).decode("ascii")
