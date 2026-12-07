from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    secret: str = "development-only-change-me"
    admin_password: str = "Admin@123"
    database_url: str = "sqlite:///./studypal.db"
    upload_dir: str = "./uploads"
    chroma_dir: str = "./chroma_db"
    groq_api_key: str = ""
    openai_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    default_llm_provider: str = "ollama"
    default_llm_model: str = "gemma2:2b"

    model_config = {
        "env_prefix": "STUDYPAL_",
        "env_file": ".env",
        "extra": "ignore",
    }


settings = Settings()
