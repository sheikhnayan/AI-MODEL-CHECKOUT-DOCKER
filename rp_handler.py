import logging
import runpod
from models import ChatRequest
from llm_client import LLMClient, OllamaUnavailableError, OllamaTimeoutError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [ai-upsell-serverless] %(message)s"
)
logger = logging.getLogger("ai_upsell_serverless")

client = LLMClient()


def handler(job):
    """RunPod Serverless handler wrapping the CartVIP AI Upselling LLMClient."""
    job_input = job.get("input") or {}

    if job_input.get("health_check"):
        return {
            "status": "ok" if client.check_health() else "degraded",
            "ollama_available": client.check_health(),
            "model": client.model_name,
        }

    try:
        request = ChatRequest(**job_input)
        response = client.generate_concierge_response(request)
        return response.model_dump() if hasattr(response, "model_dump") else response.dict()
    except OllamaUnavailableError as e:
        logger.error("Ollama unavailable: %s", e)
        return {"success": False, "error": str(e), "code": "MODEL_UNAVAILABLE"}
    except OllamaTimeoutError as e:
        logger.warning("Ollama timeout: %s", e)
        return {"success": False, "error": str(e), "code": "MODEL_TIMEOUT"}
    except Exception as e:
        logger.exception("Unexpected error in serverless handler: %s", e)
        return {"success": False, "error": str(e), "code": "SERVICE_ERROR"}


if __name__ == "__main__":
    runpod.serverless.start({"handler": handler})
