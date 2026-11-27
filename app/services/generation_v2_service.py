from pathlib import Path

from sqlalchemy.orm import Session

from app.ai.pipelines.v2.pipeline import AIPipelineV2
from app.ai.orchestrator import ai_orchestrator
from app.database.session import SessionLocal
from app.models.generation_job import GenerationJob
from app.models.project import Project
from app.storage.local_storage import LocalStorage
from app.services.generation_persistence import (
    generation_storage_reference,
    record_project_generation,
)


async def process_generation_job_v2(
    job_id: str,
    prompt: str,
    negative_prompt: str | None = None,
    use_latest_image: bool = False,
    palette: dict[str, str | None] | None = None,
) -> None:
    db: Session = SessionLocal()
    try:
        job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
        if not job:
            return

        project = db.query(Project).filter(Project.id == job.project_id).first()
        if not project:
            job.status = "failed"
            job.stage = "failed"
            job.error_message = "Associated project not found."
            db.commit()
            return

        def set_stage(stage: str) -> None:
            job.status = "processing"
            job.stage = stage
            db.commit()

        image_reference = (
            (
                generation_storage_reference(
                    project.current_image_url,
                    project.user_id,
                )
                if project.current_image_url
                else None
            )
            if use_latest_image
            else project.original_image_url
        )
        image_path = (
            await LocalStorage().get_file(image_reference)
            if image_reference
            else None
        )
        if image_path and not Path(image_path).is_file():
            raise FileNotFoundError("The project's source image was not found.")

        if use_latest_image:
            if not image_path:
                raise RuntimeError("This project has no generated image to update.")
            if palette:
                palette_values = {
                    key: palette.get(key) or getattr(project, key)
                    for key in ("primary_color", "secondary_color", "accent_color")
                }
                prompt = (
                    f"{prompt}\nPreserve the current room design, camera angle, "
                    "architecture, furniture, and layout. Change only the color "
                    f"palette: primary {palette_values['primary_color']}, secondary "
                    f"{palette_values['secondary_color']}, accent "
                    f"{palette_values['accent_color']}."
                )
            set_stage("image_generation")
            result = await ai_orchestrator.run_generation(
                prompt=prompt,
                negative_prompt=negative_prompt,
                user_id=project.user_id,
                image_path=image_path,
            )
            if not result.get("success"):
                raise RuntimeError(result.get("error", "Image generation failed."))
            output_url = result.get("output_url")
            prompt_used = prompt
        else:
            result = await AIPipelineV2().run(
                image_path=image_path,
                prompt=prompt,
                user_id=project.user_id,
                set_stage=set_stage,
                negative_prompt=negative_prompt,
                room_type=project.room_type,
                style=project.style,
            )
            output_url = result["output_url"]
            prompt_used = result.get("prompt_used", prompt)

        if not output_url:
            raise RuntimeError("The image provider returned no output URL.")
        job.status = "completed"
        job.stage = "finished"
        job.output_url = output_url
        job.error_message = None
        record_project_generation(db, project, output_url, prompt_used)
        if palette:
            for name in ("primary_color", "secondary_color", "accent_color"):
                if palette.get(name) is not None:
                    setattr(project, name, palette[name])
        db.commit()
    except Exception as exc:
        db.rollback()
        job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
        if job:
            job.status = "failed"
            job.stage = "failed"
            job.error_message = str(exc)
            db.commit()
    finally:
        db.close()
