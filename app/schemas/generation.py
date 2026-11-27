from pydantic import BaseModel
from typing import Optional

from app.schemas.palette import PaletteUpdate


class GenerationRequest(BaseModel):
    project_id: str
    prompt: str
    negative_prompt: Optional[str] = None
    use_latest_image: bool = False
    palette: Optional[PaletteUpdate] = None
    
    
class GenerationResponse(BaseModel):
    job_id: str
    status: str
    message: str