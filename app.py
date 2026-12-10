import logging
from typing import Optional
from fastapi import FastAPI, Header, HTTPException, status
from fastapi.responses import JSONResponse

from config import settings
from models import ChatRequest, ChatResponse, HealthResponse
from llm_client import LLMClient, OllamaUnavailableError, OllamaTimeoutError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [ai-upsell-service] %(message)s"
)
logger = logging.getLogger("ai_upsell_service")

app = FastAPI(
    title="CartVIP Independent AI Upselling Concierge Service",
    description="Dedicated LLM-powered AI concierge microservice for the CartVIP AI Upselling Checkout.",
    version="1.0.0"
)

client = LLMClient()

def verify_api_key(x_api_key: Optional[str] = Header(None)):
    """Authenticate incoming requests using the dedicated service API key."""
    if not settings.api_key:
        # In strict mode, if no API key is configured, reject for security
        logger.error("AI_UPSELL_SERVICE_API_KEY environment variable is not configured.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI Upsell service is missing API key configuration."
        )

    if not x_api_key or x_api_key != settings.api_key:
        logger.warning("Unauthorized request attempt with key: %s", (x_api_key[:4] + "***") if x_api_key else "NONE")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing AI Upsell service API key."
        )

@app.get("/health", response_model=HealthResponse)
def health():
    """Health check endpoint providing status of service and Ollama connectivity."""
    ollama_ok = client.check_health()
    return HealthResponse(
        status="ok" if ollama_ok else "degraded",
        service="cartvip-ai-upsell-service",
        model_provider=settings.model_provider,
        model=settings.model_name,
        ollama_available=ollama_ok
    )

@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest, x_api_key: Optional[str] = Header(None)):
    """Primary chat endpoint for conversational AI recommendations."""
    verify_api_key(x_api_key)

    try:
        response = client.generate_concierge_response(request)
        return response
    except OllamaUnavailableError as e:
        logger.error("Ollama unavailable error: %s", e)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "success": False,
                "error": str(e),
                "code": "MODEL_UNAVAILABLE"
            }
        )
    except OllamaTimeoutError as e:
        logger.warning("Ollama timeout error: %s. Returning deterministic recommendation fallback.", e)
        return client._generate_fallback_response(request)
    except ValueError as e:
        logger.error("Model JSON parsing error: %s", e)
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "success": False,
                "error": str(e),
                "code": "INVALID_MODEL_OUTPUT"
            }
        )
    except Exception as e:
        logger.exception("Unexpected error during concierge chat processing: %s", e)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "error": "Internal AI Concierge service error occurred.",
                "code": "INTERNAL_ERROR"
            }
        )

