import os
from typing import Optional

def _load_env():
    env_file = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))
    if os.path.exists(env_file):
        try:
            with open(env_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip('"').strip("'")
                        if k and k not in os.environ:
                            os.environ[k] = v
        except Exception:
            pass

_load_env()

class Settings:
    """Configuration settings for the independent AI Upselling Service."""

    def __init__(self):
        self.host: str = os.getenv("AI_UPSELL_SERVICE_HOST", "127.0.0.1")
        self.port: int = int(os.getenv("AI_UPSELL_SERVICE_PORT", "8005"))
        # Dedicated API key for Laravel-to-AI-service communication. Must be set via environment.
        self.api_key: Optional[str] = os.getenv("AI_UPSELL_SERVICE_API_KEY")
        self.model_provider: str = os.getenv("AI_UPSELL_MODEL_PROVIDER", "ollama").lower()
        self.model_name: str = os.getenv("AI_UPSELL_MODEL", "qwen2.5:3b")
        self.model_base_url: str = os.getenv("AI_UPSELL_MODEL_BASE_URL", "http://127.0.0.1:11434")
        self.request_timeout: float = float(os.getenv("AI_UPSELL_TIMEOUT", "12.0"))

settings = Settings()

