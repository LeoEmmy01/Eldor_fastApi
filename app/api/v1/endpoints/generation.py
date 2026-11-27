from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.project import Project
from app.models.generation_job import GenerationJob
from app.models.user import User
from app.core.security import get_current_user
from app.schemas.generation import GenerationRequest, GenerationResponse
from app.services.generation_service import process_generation_job
from app.services.subscriptions import has_active_paid_access

router = APIRouter()


@router.post("/generations", response_model=GenerationResponse, summary="Queue an AI generation job")
async def trigger_generation(
    payload: GenerationRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if (
        not has_active_paid_access(current_user)
        or current_user.ai_v2_generations_used < 3
    ):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Paid V1 requires an upgraded account after using the 3 free V2 generations.",
        )

    project = (
        db.query(Project)
        .filter(Project.id == payload.project_id, Project.user_id == current_user.id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not project.prompt:
        project.prompt = payload.prompt

    job = GenerationJob(project_id=project.id, status="queued", stage="initialization")
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(
        process_generation_job,
        job.id,
        payload.prompt,
        payload.negative_prompt,
    )

    return {
        "job_id": job.id,
        "status": job.status,
        "message": "Generation job queued.",
    }


@router.get("/generations/{job_id}", summary="Check status of a queued generation job")
def check_job_status(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = (
        db.query(GenerationJob)
        .join(Project, Project.id == GenerationJob.project_id)
        .filter(GenerationJob.id == job_id, Project.user_id == current_user.id)
        .first()
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    return {
        "job_id": job.id,
        "status": job.status,
        "stage": job.stage,
        "output_url": job.output_url,
        "error_message": job.error_message,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
    }