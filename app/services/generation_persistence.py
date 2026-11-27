from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.design_version import DesignVersion
from app.models.project import Project


def generation_storage_reference(output_url: str, user_id: str) -> str:
    parsed = urlsplit(output_url)
    filename = Path(unquote(parsed.path)).name
    if not filename or parse_qs(parsed.query).get("kind") != ["generations"]:
        raise ValueError("The generation output URL is not a stored generation file.")
    return f"generations/{user_id}/{filename}"


def record_project_generation(
    db: Session,
    project: Project,
    output_url: str,
    prompt_used: str,
) -> None:
    latest_version = (
        db.query(func.max(DesignVersion.version_number))
        .filter(DesignVersion.project_id == project.id)
        .scalar()
    )
    project.current_image_url = output_url
    db.add(
        DesignVersion(
            project_id=project.id,
            version_number=(latest_version or 0) + 1,
            image_url=output_url,
            prompt_used=prompt_used,
        )
    )
