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


async def post_image_json(
    url: str,
    payload: dict,
    headers: dict[str, str],
    stage: str,
    field: str = "image",
) -> bytes:
    response = await post_bytes(
        url,
        json.dumps(payload).encode("utf-8"),
        {"Content-Type": "application/json", **headers},
        stage,
    )
    return extract_image(response, stage, field=field)


def image_data_url(image: bytes, mime_type: str = "image/jpeg") -> str:
    encoded = base64.b64encode(image).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def encode_image(image: bytes) -> str:
    return base64.b64encode(image).decode("ascii")


def extract_image(response: bytes | dict, stage: str, field: str = "image") -> bytes:
    if isinstance(response, bytes) and response.startswith(
        (b"\x89PNG", b"\xff\xd8", b"RIFF")
    ):
        return response
    try:
        result = response if isinstance(response, dict) else json.loads(response)
        if isinstance(result, dict):
            value = result.get(field)
            if isinstance(value, dict):
                value = value.get("data")
            if isinstance(value, str):
                if value.startswith("data:") and "," in value:
                    value = value.split(",", 1)[1]
                return base64.b64decode(value, validate=True)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        pass
    raise PipelineStageError(f"{stage} did not return a usable {field} image.")


def required_api(
    endpoint: str,
    api_key: str,
    stage: str,
) -> tuple[str, dict[str, str]]:
    if not endpoint:
        raise PipelineStageError(f"{stage} API URL is not configured.")
    if not api_key:
        raise PipelineStageError(f"{stage} API key is not configured.")
    return endpoint, {"Authorization": f"Bearer {api_key}"}
