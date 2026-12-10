import os
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

# Configure environment for tests before importing app
os.environ["AI_UPSELL_SERVICE_API_KEY"] = "test-secret-key-12345"
os.environ["AI_UPSELL_SERVICE_PORT"] = "8005"

from config import settings
settings.api_key = "test-secret-key-12345"

from app import app
from llm_client import OllamaUnavailableError, OllamaTimeoutError
from models import ChatResponse

client = TestClient(app)

SAMPLE_PAYLOAD = {
    "message": "We will be 20 people coming on 14th April 2027. My budget is 5000. I want the best experience.",
    "context": {
        "guests": 2
    },
    "history": [],
    "venue": {
        "name": "Larry Flynt's Hustler Club Las Vegas",
        "slug": "vegashustlerclub"
    },
    "current_package_id": 32,
    "packages": [
        {
            "id": 32,
            "name": "Free Ride, Entry & Drink",
            "unit_price": 0.0,
            "is_multiple": True,
            "subtotal": 0.0,
            "grand_total": 0.0,
            "is_eligible": True,
            "benefits": ["Free admission"]
        },
        {
            "id": 142,
            "name": "All-Inclusive Night",
            "unit_price": 99.0,
            "is_multiple": True,
            "subtotal": 1980.0,
            "grand_total": 2294.82,
            "is_eligible": True,
            "benefits": ["Transportation", "Club Admission", "4 Drinks"]
        },
        {
            "id": 125,
            "name": "Murray's Halloween Madhouse GA Ticket",
            "unit_price": 36.66,
            "is_multiple": True,
            "subtotal": 733.2,
            "grand_total": 849.78,
            "is_eligible": False,
            "ineligibility_reason": "Only available on Thursdays in October",
            "benefits": ["Admission to Halloween show"]
        }
    ]
}

def test_health_endpoint():
    with patch("llm_client.LLMClient.check_health", return_value=True):
        res = client.get("/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ok"
        assert data["service"] == "cartvip-ai-upsell-service"
        assert data["ollama_available"] is True

def test_chat_unauthorized_without_key():
    res = client.post("/chat", json=SAMPLE_PAYLOAD)
    assert res.status_code == 401
    assert "Invalid or missing" in res.json()["detail"]

def test_chat_unauthorized_with_wrong_key():
    res = client.post("/chat", json=SAMPLE_PAYLOAD, headers={"x-api-key": "wrong-key"})
    assert res.status_code == 401

def test_chat_successful_mocked():
    mock_resp = ChatResponse(
        success=True,
        intent="best_overall",
        guests=20,
        event_date="2027-04-14",
        budget=5000.0,
        preference="premium",
        clarification_needed=False,
        recommended_package_ids=[142],
        explanation="All-Inclusive Night is the premier option within your $5000 budget.",
        reply="For your party of 20, I recommend All-Inclusive Night.",
        model_used="qwen2.5:3b"
    )

    with patch("llm_client.LLMClient.generate_concierge_response", return_value=mock_resp):
        res = client.post("/chat", json=SAMPLE_PAYLOAD, headers={"x-api-key": "test-secret-key-12345"})
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["intent"] == "best_overall"
        assert data["guests"] == 20
        assert data["budget"] == 5000.0
        assert data["recommended_package_ids"] == [142]
        assert "All-Inclusive Night" in data["reply"]

def test_chat_ollama_unavailable_returns_503():
    with patch("llm_client.LLMClient.generate_concierge_response", side_effect=OllamaUnavailableError("Ollama is down")):
        res = client.post("/chat", json=SAMPLE_PAYLOAD, headers={"x-api-key": "test-secret-key-12345"})
        assert res.status_code == 503
        data = res.json()
        assert data["success"] is False
        assert data["code"] == "MODEL_UNAVAILABLE"
        assert "Ollama is down" in data["error"]

def test_chat_invalid_model_output_returns_502():
    with patch("llm_client.LLMClient.generate_concierge_response", side_effect=ValueError("Invalid JSON from LLM")):
        res = client.post("/chat", json=SAMPLE_PAYLOAD, headers={"x-api-key": "test-secret-key-12345"})
        assert res.status_code == 502
        data = res.json()
        assert data["success"] is False
        assert data["code"] == "INVALID_MODEL_OUTPUT"

def test_chat_ollama_timeout_returns_504():
    with patch("llm_client.LLMClient.generate_concierge_response", side_effect=OllamaTimeoutError("Inference timed out")):
        res = client.post("/chat", json=SAMPLE_PAYLOAD, headers={"x-api-key": "test-secret-key-12345"})
        assert res.status_code == 504
        data = res.json()
        assert data["success"] is False
        assert data["code"] == "MODEL_TIMEOUT"
        assert "timed out" in data["error"]

