from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./data/app.db"
    redis_url: str = "redis://redis:6379/0"
    qdrant_url: str = "http://qdrant:6333"
    ollama_base_url: str = "http://ollama:11434"
    backend_base_url: str = "http://backend:8000"

    # Worker control
    agent_worker_image: str = "agentos-agent-worker:dev"
    docker_socket: str = "/var/run/docker.sock"

    # LLM defaults
    orchestrator_model: str = "qwen2.5:14b"
    worker_model: str = "llama3.1:8b"
    embed_model: str = "nomic-embed-text"

settings = Settings()
