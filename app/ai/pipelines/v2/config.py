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
    gemini_model: str = Field("gemini-2.5-flash", validation_alias="GEMINI_MODEL")
    gemini_api_url: str = Field(
        "https://generativelanguage.googleapis.com/v1beta/models",
        validation_alias="GEMINI_API_URL",
    )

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
