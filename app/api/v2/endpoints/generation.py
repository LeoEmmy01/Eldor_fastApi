from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.session import get_db
from app.models.generation_job import GenerationJob
from app.models.project import Project
from app.models.user import User
from app.schemas.generation import GenerationRequest, GenerationResponse
from app.services.generation_service import process_generation_job
from app.services.generation_v2_service import process_generation_job_v2
from app.services.subscriptions import has_active_paid_access

router = APIRouter()
FREE_V2_GENERATION_LIMIT = 3


@router.post(
    "/generations",
    response_model=GenerationResponse,
    summary="Queue an AI v2 generation job",
)
async def trigger_generation_v2(
    payload: GenerationRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    account = (
        db.query(User)
        .filter(User.id == current_user.id)
        .with_for_update()
        .first()
    )
    if not account:
        raise HTTPException(status_code=401, detail="User account not found")

    project = db.query(Project).filter(
        Project.id == payload.project_id, Project.user_id == account.id
    ).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    use_paid_v1 = account.ai_v2_generations_used >= FREE_V2_GENERATION_LIMIT
    if use_paid_v1 and not has_active_paid_access(account):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Your 3 free V2 generations are used. Upgrade your account to continue with paid V1.",
        )

    if not use_paid_v1:
        account.ai_v2_generations_used += 1

    job = GenerationJob(project_id=project.id, status="queued", stage="initialization")
    db.add(job)
    db.commit()
    db.refresh(job)

    if use_paid_v1:
        background_tasks.add_task(
            process_generation_job,
            job.id,
            payload.prompt,
            payload.negative_prompt,
        )
        message = "Free V2 allowance exhausted; paid V1 generation queued."
    else:
        background_tasks.add_task(
            process_generation_job_v2,
            job.id,
            payload.prompt,
            payload.negative_prompt,
        )
        message = "Free V2 generation job queued."
    return {
        "job_id": job.id,
        "status": job.status,
        "message": message,
    }


@router.get(
    "/generations/access",
    summary="Check whether the current account can generate",
)
def get_generation_access(
    current_user: User = Depends(get_current_user),
):
    remaining = max(
        0,
        FREE_V2_GENERATION_LIMIT - current_user.ai_v2_generations_used,
    )
    return {
        "allowed": remaining > 0 or has_active_paid_access(current_user),
        "free_generations_remaining": remaining,
    }


@router.get(
    "/generations/{job_id}",
    summary="Check status of a v2 generation job",
)
def check_generation_v2_status(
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
