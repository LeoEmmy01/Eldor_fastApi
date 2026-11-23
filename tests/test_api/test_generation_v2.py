import asyncio
import io
import uuid

from PIL import Image

from app.ai.pipelines.v2 import pipeline as pipeline_module
from app.ai.pipelines.v2.config import AIPipelineV2Settings
from app.ai.pipelines.v2.pipeline import AIPipelineV2
from app.core.config import settings
from app.models.user import User


def _png_bytes(color: tuple[int, int, int] = (32, 64, 96)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buffer, format="PNG")
    return buffer.getvalue()


def _create_user_and_project(client):
    email = f"v2-{uuid.uuid4().hex[:8]}@example.com"
    password = "Secret123!"
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert registered.status_code in (200, 201), registered.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    auth_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    upload = client.post(
        "/api/v1/upload",
        headers=auth_headers,
        files={"file": ("room.jpg", b"\xff\xd8\xffroom-image", "image/jpeg")},
    )
    assert upload.status_code == 200, upload.text
    project = client.post(
        "/api/v1/projects/",
        headers=auth_headers,
        json={"title": "V2 project", "image_filename": upload.json()["filename"]},
    )
    assert project.status_code == 200, project.text
    return email, auth_headers, upload.json(), project.json()


def test_v2_stage_tokens_use_render_environment_names():
    config = AIPipelineV2Settings(
        _env_file=None,
        Groq_TOKEN="groq-token",
        Gemini_TOKEN="gemini-token",
        GroundingDINO_TOKEN="grounding-dino-token",
        SAM2_TOKEN="sam2-token",
        DepthAnything_TOKEN="depth-token",
        Flux_TOKEN="flux-token",
        Inpainting_TOKEN="inpainting-token",
        RealESRGAN_TOKEN="upscale-token",
        OpenRouter_TOKEN="quality-token",
    )
    assert [
        config.groq_token,
        config.gemini_token,
        config.grounding_dino_token,
        config.sam2_token,
        config.depth_anything_token,
        config.flux_token,
        config.inpainting_token,
        config.realesrgan_token,
        config.openrouter_token,
    ] == [
        "groq-token",
        "gemini-token",
        "grounding-dino-token",
        "sam2-token",
        "depth-token",
        "flux-token",
        "inpainting-token",
        "upscale-token",
        "quality-token",
    ]


def test_v2_pipeline_calls_separate_stages_in_order(monkeypatch, tmp_path):
    source_path = tmp_path / "source.png"
    source_path.write_bytes(_png_bytes())
    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(tmp_path / "storage"))
    calls = []

    class Prompt:
        async def enhance(self, prompt, negative_prompt):
            calls.append("prompt_intelligence")
            assert negative_prompt == "no clutter"
            return "Warm modern living room"

    class Room:
        async def analyze(self, image):
            calls.append("room_understanding")
            return {"room_type": "living room"}

    class Detection:
        async def detect(self, image):
            calls.append("object_detection")
            return [{"label": "sofa", "box": {"xmin": 0.1}}]

    class Segment:
        async def segment(self, image, detections):
            calls.append("segmentation")
            return _png_bytes((255, 255, 255))

    class Depth:
        async def estimate(self, image):
            calls.append("depth_estimation")
            return _png_bytes()

    class Flux:
        async def generate(self, prompt, room):
            calls.append("image_generation")
            return _png_bytes((100, 120, 140))

    class Editing:
        async def inpaint(self, image, mask, depth_map, prompt, detections):
            calls.append("inpainting")
            assert detections[0]["label"] == "sofa"
            return image

    class Upscale:
        async def upscale(self, image):
            calls.append("upscaling")
            return image

    class Quality:
        async def inspect(self, image, room, prompt):
            calls.append("quality_check")
            return {"passes": True}

    monkeypatch.setattr(pipeline_module, "PromptIntelligence", Prompt)
    monkeypatch.setattr(pipeline_module, "RoomUnderstanding", Room)
    monkeypatch.setattr(pipeline_module, "ObjectDetection", Detection)
    monkeypatch.setattr(pipeline_module, "Segmentation", Segment)
    monkeypatch.setattr(pipeline_module, "DepthEstimation", Depth)
    monkeypatch.setattr(pipeline_module, "FluxGeneration", Flux)
    monkeypatch.setattr(pipeline_module, "ImageEditing", Editing)
    monkeypatch.setattr(pipeline_module, "Upscaling", Upscale)
    monkeypatch.setattr(pipeline_module, "QualityCheck", Quality)

    stages = []
    result = asyncio.run(
        AIPipelineV2().run(
            image_path=str(source_path),
            prompt="Make the room warm",
            negative_prompt="no clutter",
            user_id="test-user",
            set_stage=stages.append,
        )
    )

    expected_stages = [
        "prompt_intelligence",
        "room_understanding",
        "object_detection",
        "segmentation",
        "depth_estimation",
        "image_generation",
        "inpainting",
        "upscaling",
        "quality_check",
    ]
    assert calls == expected_stages
    assert stages == expected_stages
    assert result["success"] is True
    output_name = result["output_url"].split("/")[-1].split("?")[0]
    assert (
        tmp_path / "storage" / "generations" / "test-user" / output_name
    ).is_file()


def test_v2_route_is_mounted_and_requires_auth(client):
    response = client.post("/api/v2/generations", json={})
    assert response.status_code == 401


def test_free_quota_and_paid_v1_fallback(client, db, monkeypatch):
    from app.api.v1.endpoints.uploads import storage
    from app.api.v2.endpoints import generation

    v2_jobs = []
    v1_jobs = []

    async def record_v2(*args, **kwargs):
        v2_jobs.append(args)

    async def record_v1(*args, **kwargs):
        v1_jobs.append(args)

    monkeypatch.setattr(generation, "process_generation_job_v2", record_v2)
    monkeypatch.setattr(generation, "process_generation_job", record_v1)
    email, auth_headers, upload, project = _create_user_and_project(client)

    for _ in range(3):
        queued = client.post(
            "/api/v2/generations",
            headers=auth_headers,
            json={"project_id": project["id"], "prompt": "Add warm lighting"},
        )
        assert queued.status_code == 200, queued.text
        assert "V2" in queued.json()["message"]

    exhausted = client.post(
        "/api/v2/generations",
        headers=auth_headers,
        json={"project_id": project["id"], "prompt": "Add warm lighting"},
    )
    assert exhausted.status_code == 402
    assert len(v2_jobs) == 3
    assert not v1_jobs

    direct_v1 = client.post(
        "/api/v1/generations",
        headers=auth_headers,
        json={"project_id": project["id"], "prompt": "Bypass free quota"},
    )
    assert direct_v1.status_code == 402

    user = db.query(User).filter(User.email == email).first()
    user.is_paid = True
    db.commit()

    paid = client.post(
        "/api/v2/generations",
        headers=auth_headers,
        json={"project_id": project["id"], "prompt": "Add warm lighting"},
    )
    assert paid.status_code == 200, paid.text
    assert "paid V1" in paid.json()["message"]
    assert len(v1_jobs) == 1
    assert len(v2_jobs) == 3

    asyncio.run(
        storage.delete_file(
            f"uploads/{project['user_id']}/{upload['filename']}"
        )
    )
