import asyncio
import base64
import io
from pathlib import Path
import uuid
from sqlalchemy.orm import sessionmaker

from PIL import Image

from app.ai.pipelines.v2 import pipeline as pipeline_module
from app.ai.pipelines.v2 import openrouter_image_generation
from app.ai.pipelines.v2 import prompt_intelligence
from app.ai.pipelines.v2.config import AIPipelineV2Settings
from app.ai.pipelines.v2.pipeline import AIPipelineV2
from app.core.config import settings
from app.models.user import User


def _png_bytes(color: tuple[int, int, int] = (32, 64, 96)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buffer, format="PNG")
    return buffer.getvalue()


def _jpeg_bytes(color: tuple[int, int, int] = (32, 64, 96)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buffer, format="JPEG")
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


def test_v2_stage_tokens_use_render_environment_names(monkeypatch):
    monkeypatch.setenv("Groq_TOKEN", "groq-token")
    monkeypatch.setenv("Gemini_TOKEN", "gemini-token")
    monkeypatch.setenv("OpenRouter_TOKEN", "openrouter-token")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setenv(
        "OPENROUTER_IMAGE_MODEL", "recraft/recraft-v4.1-flash-v2:free"
    )
    config = AIPipelineV2Settings(_env_file=None)
    assert [
        config.groq_token,
        config.gemini_token,
        config.openrouter_token,
    ] == [
        "groq-token",
        "gemini-token",
        "openrouter-token",
    ]
    assert config.groq_model == "openai/gpt-oss-20b"
    assert config.gemini_model == "gemini-3.8-flash"
    assert config.openrouter_image_model == "recraft/recraft-v4.1-flash-v2:free"


def test_groq_prompt_refinement_identifies_application(monkeypatch):
    settings = prompt_intelligence.v2_settings
    monkeypatch.setattr(settings, "groq_token", "groq-secret")
    captured = {}

    async def fake_post_json(url, payload, headers, stage):
        captured["url"] = url
        captured["headers"] = headers
        captured["stage"] = stage
        return {"choices": [{"message": {"content": "Refined prompt"}}]}

    monkeypatch.setattr(prompt_intelligence, "post_json", fake_post_json)
    result = asyncio.run(
        prompt_intelligence.PromptIntelligence().enhance(
            "Make a cozy living room",
            {"room_type": "living room"},
        )
    )

    assert result == "Refined prompt"
    assert captured["headers"] == {
        "Authorization": "Bearer groq-secret",
        "User-Agent": "EldorSketch/1.0",
    }
    assert captured["stage"] == "Groq prompt refinement"


def test_openrouter_image_generation_uses_model_without_reference_image(monkeypatch):
    settings = openrouter_image_generation.v2_settings
    monkeypatch.setattr(settings, "openrouter_token", "openrouter-secret")
    monkeypatch.setattr(
        settings,
        "openrouter_image_model",
        "recraft/recraft-v4.1-flash-v2:free",
    )
    captured = {}

    async def fake_post_json(url, payload, headers, stage):
        captured["url"] = url
        captured["payload"] = payload
        captured["headers"] = headers
        captured["stage"] = stage
        return {
            "data": [
                {"b64_json": base64.b64encode(_png_bytes()).decode("ascii")}
            ]
        }

    monkeypatch.setattr(openrouter_image_generation, "post_json", fake_post_json)
    result = asyncio.run(
        openrouter_image_generation.OpenRouterImageGeneration().generate(
            "A bright living room",
        )
    )

    assert result.startswith(b"\x89PNG")
    assert captured["url"] == "https://openrouter.ai/api/v1/images"
    assert captured["payload"]["model"] == "recraft/recraft-v4.1-flash-v2:free"
    assert captured["payload"]["prompt"] == "A bright living room"
    assert "input_references" not in captured["payload"]
    assert captured["headers"]["Authorization"] == "Bearer openrouter-secret"


def test_v2_pipeline_calls_separate_stages_in_order(monkeypatch, tmp_path):
    source_path = tmp_path / "source.png"
    source_path.write_bytes(_png_bytes())
    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(tmp_path / "storage"))
    calls = []

    class Prompt:
        async def enhance(self, prompt, room_analysis, negative_prompt):
            calls.append("prompt_intelligence")
            assert negative_prompt == "no clutter"
            assert room_analysis == {"room_type": "living room"}
            return "Warm modern living room"

    class Room:
        async def analyze(self, image):
            calls.append("room_understanding")
            return {"room_type": "living room"}

    class OpenRouterImage:
        async def generate(self, prompt):
            calls.append("image_generation")
            assert prompt == "Warm modern living room"
            return _jpeg_bytes((100, 120, 140))

    monkeypatch.setattr(pipeline_module, "PromptIntelligence", Prompt)
    monkeypatch.setattr(pipeline_module, "RoomUnderstanding", Room)
    monkeypatch.setattr(
        pipeline_module, "OpenRouterImageGeneration", OpenRouterImage
    )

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
        "room_understanding",
        "prompt_intelligence",
        "image_generation",
    ]
    assert calls == expected_stages
    assert stages == expected_stages
    assert result["success"] is True
    output_name = result["output_url"].split("/")[-1].split("?")[0]
    assert (
        tmp_path / "storage" / "generations" / "test-user" / output_name
    ).is_file()


def test_v2_pipeline_generates_without_a_source_photo(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(tmp_path / "storage"))
    calls = []

    class Room:
        async def analyze(self, image):
            raise AssertionError("Room analysis should be skipped without a photo.")

    class Prompt:
        async def enhance(self, prompt, room_analysis, negative_prompt):
            calls.append(room_analysis)
            assert room_analysis["room_type"] == "Bedroom"
            assert room_analysis["style"] == "Japandi"
            return "A new Japandi bedroom"

    class OpenRouterImage:
        async def generate(self, prompt):
            assert prompt == "A new Japandi bedroom"
            return _jpeg_bytes()

    monkeypatch.setattr(pipeline_module, "RoomUnderstanding", Room)
    monkeypatch.setattr(pipeline_module, "PromptIntelligence", Prompt)
    monkeypatch.setattr(
        pipeline_module, "OpenRouterImageGeneration", OpenRouterImage
    )

    stages = []
    result = asyncio.run(
        AIPipelineV2().run(
            image_path=None,
            prompt="Create a calm bedroom",
            user_id="text-only-user",
            set_stage=stages.append,
            room_type="Bedroom",
            style="Japandi",
        )
    )

    assert calls[0]["layout"] == "Create a new, practical room layout."
    assert stages == [
        "room_understanding",
        "prompt_intelligence",
        "image_generation",
    ]
    assert result["success"] is True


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

    exhausted_access = client.get(
        "/api/v2/generations/access",
        headers=auth_headers,
    )
    assert exhausted_access.status_code == 200
    assert exhausted_access.json()["allowed"] is False
    assert exhausted_access.json()["free_generations_remaining"] == 0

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
    assert client.get(
        "/api/v2/generations/access",
        headers=auth_headers,
    ).json()["allowed"] is True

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


def test_palette_regeneration_updates_existing_project_and_render(
    client, db, monkeypatch, tmp_path
):
    from app.core.config import settings
    from app.models.design_version import DesignVersion
    from app.models.project import Project
    from app.services import generation_v2_service

    _, auth_headers, upload, project_json = _create_user_and_project(client)
    project = db.query(Project).filter(Project.id == project_json["id"]).first()
    project_id = project.id
    project.current_image_url = "/api/v1/files/current.png?kind=generations"
    project.prompt = "A calm Japandi living room"
    db.commit()

    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(tmp_path))
    source_path = tmp_path / "generations" / project.user_id / "current.png"
    source_path.parent.mkdir(parents=True)
    source_path.write_bytes(_png_bytes())
    worker_sessions = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    monkeypatch.setattr(generation_v2_service, "SessionLocal", worker_sessions)

    captured = {}

    async def generate_image(**kwargs):
        captured.update(kwargs)
        return {
            "success": True,
            "output_url": "/api/v1/files/updated.png?kind=generations",
        }

    monkeypatch.setattr(
        generation_v2_service.ai_orchestrator,
        "run_generation",
        generate_image,
    )

    response = client.post(
        "/api/v2/generations",
        headers=auth_headers,
        json={
            "project_id": project_id,
            "prompt": project.prompt,
            "use_latest_image": True,
            "palette": {
                "primary_color": "#112233",
                "secondary_color": "#445566",
                "accent_color": "#778899",
            },
        },
    )

    assert response.status_code == 200, response.text
    assert "current room design" in captured["prompt"]
    assert captured["image_path"] == str(source_path)
    assert db.query(Project).filter(Project.id == project_id).count() == 1
    project = db.query(Project).filter(Project.id == project_id).first()
    assert project.current_image_url == "/api/v1/files/updated.png?kind=generations"
    assert project.primary_color == "#112233"
    assert project.secondary_color == "#445566"
    assert project.accent_color == "#778899"
    versions = (
        db.query(DesignVersion)
        .filter(DesignVersion.project_id == project_id)
        .all()
    )
    assert len(versions) == 1
    assert versions[0].image_url == project.current_image_url
    from app.api.v1.endpoints.uploads import storage

    asyncio.run(
        storage.delete_file(
            f"uploads/{project.user_id}/{upload['filename']}"
        )
    )


def test_style_preview_generates_4k_image_once_and_serves_thumbnail(
    client, monkeypatch, tmp_path
):
    from app.api.v1.endpoints import style_previews
    from app.core.config import settings
    from PIL import Image
    from app.api.v1.endpoints.uploads import storage

    _, auth_headers, upload, project = _create_user_and_project(client)
    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(tmp_path))
    calls = {"generation": 0, "upscale": 0}

    class OpenRouter:
        async def generate(self, prompt, aspect_ratio):
            calls["generation"] += 1
            assert "Japandi" in prompt
            assert aspect_ratio == "16:9"
            return _png_bytes()

    class Upscaler:
        async def upscale_image(self, image_path, scale_factor=4):
            calls["upscale"] += 1
            assert scale_factor == 4
            output_path = Path(image_path).with_name("upscaled.png")
            Image.new("RGB", (3840, 2160), (80, 100, 120)).save(output_path)
            return {"success": True, "upscaled_url": str(output_path)}

    monkeypatch.setattr(style_previews, "OpenRouterImageGeneration", OpenRouter)
    monkeypatch.setattr(style_previews, "ImageUpscalePipeline", Upscaler)

    response = client.get(
        "/api/v1/style-previews/japandi?size=4k",
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    with Image.open(io.BytesIO(response.content)) as preview:
        assert preview.size == (3840, 2160)

    thumbnail = client.get(
        "/api/v1/style-previews/japandi?size=thumbnail",
        headers=auth_headers,
    )
    assert thumbnail.status_code == 200, thumbnail.text
    with Image.open(io.BytesIO(thumbnail.content)) as preview:
        assert preview.size == (640, 360)
    assert calls == {"generation": 1, "upscale": 1}

    asyncio.run(
        storage.delete_file(
            f"uploads/{project['user_id']}/{upload['filename']}"
        )
    )
