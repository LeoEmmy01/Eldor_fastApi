from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AIPipelineV2Settings(BaseSettings):
    groq_token: str = Field("", validation_alias="Groq_TOKEN")
    groq_model: str = Field(
        "llama-3.3-70b-versatile", validation_alias="GROQ_MODEL"
    )
    groq_api_url: str = Field(
        "https://api.groq.com/openai/v1/chat/completions",
        validation_alias="GROQ_API_URL",
    )

    gemini_token: str = Field("", validation_alias="Gemini_TOKEN")
    gemini_model: str = Field("gemini-3.8-flash", validation_alias="GEMINI_MODEL")
    gemini_api_url: str = Field(
        "https://generativelanguage.googleapis.com/v1beta/models",
        validation_alias="GEMINI_API_URL",
    )

    grounding_dino_token: str = Field("", validation_alias="GroundingDINO_TOKEN")
    object_detection_api_url: str = Field(
        "", validation_alias="GROUNDING_DINO_API_URL"
    )
    object_detection_model: str = Field(
        "IDEA-Research/grounding-dino-tiny",
        validation_alias="GROUNDING_DINO_MODEL",
    )
    openrouter_quality_api_url: str = Field(
        "https://openrouter.ai/api/v1/chat/completions",
        validation_alias="OPENROUTER_API_URL",
    )
    openrouter_quality_model: str = Field(
        "", validation_alias="QUALITY_VISION_MODEL"
    )

    sam2_api_url: str = Field("", validation_alias="SAM2_API_URL")
    sam2_token: str = Field("", validation_alias="SAM2_TOKEN")
    depth_anything_api_url: str = Field(
        "", validation_alias="DEPTH_ANYTHING_API_URL"
    )
    depth_anything_token: str = Field("", validation_alias="DepthAnything_TOKEN")
    flux_api_url: str = Field(
        "https://pollinations.ai", validation_alias="FLUX_API_URL"
    )
    flux_token: str = Field("", validation_alias="Flux_TOKEN")
    flux_model: str = Field("", validation_alias="FLUX_MODEL")
    inpainting_api_url: str = Field(
        "", validation_alias="INPAINTING_API_URL"
    )
    inpainting_token: str = Field("", validation_alias="Inpainting_TOKEN")
    realesrgan_api_url: str = Field(
        "", validation_alias="REALESRGAN_API_URL"
    )
    realesrgan_token: str = Field("", validation_alias="RealESRGAN_TOKEN")
    openrouter_token: str = Field("", validation_alias="OpenRouter_TOKEN")
    openrouter_image_model: str = Field(
        "recraft/recraft-v4.1-flash-v2:free",
        validation_alias="OPENROUTER_IMAGE_MODEL",
    )
    openrouter_image_api_url: str = Field(
        "https://openrouter.ai/api/v1/images",
        validation_alias="OPENROUTER_IMAGE_API_URL",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


v2_settings = AIPipelineV2Settings()
