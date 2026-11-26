from sqlalchemy.orm import Session

from app.ai.pipelines.v2.pipeline import AIPipelineV2
from app.database.session import SessionLocal
from app.models.generation_job import GenerationJob
from app.models.project import Project
from app.storage.local_storage import LocalStorage


async def process_generation_job_v2(
    job_id: str,
    prompt: str,
    negative_prompt: str | None = None,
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

        image_path = (
            await LocalStorage().get_file(project.original_image_url)
            if project.original_image_url
            else None
        )
        pipeline = AIPipelineV2()
        result = await pipeline.run(
            image_path=image_path,
            prompt=prompt,
            user_id=project.user_id,
            set_stage=set_stage,
            negative_prompt=negative_prompt,
            room_type=project.room_type,
            style=project.style,
        )
        job.status = "completed"
        job.stage = "finished"
        job.output_url = result["output_url"]
        job.error_message = None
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
