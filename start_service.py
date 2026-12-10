#!/usr/bin/env python3
import sys
import uvicorn
from config import settings

def main():
    print(f"Starting CartVIP AI Upselling Service on http://{settings.host}:{settings.port}")
    print(f"Model Provider: {settings.model_provider} | Model: {settings.model_name}")
    print(f"Ollama Base URL: {settings.model_base_url}")
    if not settings.api_key:
        print("WARNING: AI_UPSELL_SERVICE_API_KEY is not set! Authenticated endpoints will reject requests.")
    else:
        print("API Key authentication configured.")

    uvicorn.run(
        "app:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        log_level="info"
    )

if __name__ == "__main__":
    main()

