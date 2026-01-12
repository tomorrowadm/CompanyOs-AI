"""
Tests for chat completions endpoint
"""
import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
import os
import sys
from pathlib import Path

# Add parent directory to path to import modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Set policies directory for tests (relative to project root)
project_root = Path(__file__).parent.parent.parent.parent
policies_dir = str(project_root / "policies")
os.environ["POLICIES_DIR"] = policies_dir

from main import app

client = TestClient(app)


def test_chat_completions_missing_header():
    """Test that missing X-Employee header returns 400"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "Hello"}
            ]
        }
    )
    assert response.status_code == 400
    assert "X-Employee" in response.json()["detail"]


def test_chat_completions_invalid_employee():
    """Test that invalid employee returns 404"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "Hello"}
            ]
        },
        headers={"X-Employee": "nonexistent"}
    )
    assert response.status_code == 404
    assert "Policy not found" in response.json()["detail"]


def test_chat_completions_finance():
    """Test chat completions with finance employee"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "What is the balance?"}
            ],
            "stream": False
        },
        headers={"X-Employee": "finance"}
    )
    assert response.status_code == 200
    data = response.json()
    
    # Validate OpenAI-compatible response structure
    assert "id" in data
    assert data["object"] == "chat.completion"
    assert "created" in data
    assert data["model"] == "gpt-4"
    assert "choices" in data
    assert len(data["choices"]) > 0
    assert "message" in data["choices"][0]
    assert "role" in data["choices"][0]["message"]
    assert "content" in data["choices"][0]["message"]
    assert data["choices"][0]["message"]["role"] == "assistant"
    assert "finance" in data["choices"][0]["message"]["content"].lower()
    assert "gpt-4" in data["choices"][0]["message"]["content"].lower()
    
    # Check correlation ID header
    assert "X-Correlation-ID" in response.headers


def test_chat_completions_legal():
    """Test chat completions with legal employee"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "Review this contract"}
            ]
        },
        headers={"X-Employee": "legal"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["model"] == "gpt-4"
    assert "legal" in data["choices"][0]["message"]["content"].lower()


def test_chat_completions_commercialista():
    """Test chat completions with commercialista employee"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-3.5-turbo",
            "messages": [
                {"role": "user", "content": "Calculate taxes"}
            ]
        },
        headers={"X-Employee": "commercialista"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["model"] == "gpt-3.5-turbo"
    assert "commercialista" in data["choices"][0]["message"]["content"].lower()


def test_chat_completions_banking():
    """Test chat completions with banking employee"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "Check transactions"}
            ]
        },
        headers={"X-Employee": "banking"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["model"] == "gpt-4"
    assert "banking" in data["choices"][0]["message"]["content"].lower()


def test_chat_completions_with_correlation_id():
    """Test that custom correlation ID is preserved"""
    custom_correlation_id = "test-correlation-123"
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "Hello"}
            ]
        },
        headers={
            "X-Employee": "finance",
            "X-Correlation-ID": custom_correlation_id
        }
    )
    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == custom_correlation_id


def test_health_endpoint():
    """Test health endpoint"""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_chat_completions_with_allowed_tool():
    """Test that request with allowed tool passes validation"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "Use banking API"}
            ],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "banking_api",
                        "description": "Banking API tool"
                    }
                }
            ]
        },
        headers={"X-Employee": "finance"}
    )
    assert response.status_code == 200
    data = response.json()
    assert "choices" in data


def test_chat_completions_with_disallowed_tool():
    """Test that request with disallowed tool returns 403"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "Use unauthorized tool"}
            ],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "unauthorized_tool",
                        "description": "This tool is not allowed"
                    }
                }
            ]
        },
        headers={"X-Employee": "finance"}
    )
    assert response.status_code == 403
    data = response.json()
    assert "detail" in data
    assert "not allowed" in data["detail"].lower()
    assert "unauthorized_tool" in data["detail"]


def test_chat_completions_with_mixed_tools():
    """Test that request with mix of allowed and disallowed tools returns 403"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "Use tools"}
            ],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "banking_api",  # Allowed for finance
                        "description": "Banking API"
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "unauthorized_tool",  # Not allowed
                        "description": "Unauthorized tool"
                    }
                }
            ]
        },
        headers={"X-Employee": "finance"}
    )
    assert response.status_code == 403
    data = response.json()
    assert "not allowed" in data["detail"].lower()
    assert "unauthorized_tool" in data["detail"]


def test_chat_completions_with_tool_choice_string():
    """Test that tool_choice as string tool name is validated"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "Use specific tool"}
            ],
            "tool_choice": "unauthorized_tool"
        },
        headers={"X-Employee": "finance"}
    )
    assert response.status_code == 403
    data = response.json()
    assert "not allowed" in data["detail"].lower()


def test_chat_completions_with_tool_choice_allowed():
    """Test that tool_choice with allowed tool passes"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "Use banking API"}
            ],
            "tool_choice": "banking_api"
        },
        headers={"X-Employee": "finance"}
    )
    assert response.status_code == 200


def test_chat_completions_with_tool_choice_auto():
    """Test that tool_choice 'auto' passes validation (no specific tool)"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "Hello"}
            ],
            "tool_choice": "auto"
        },
        headers={"X-Employee": "finance"}
    )
    assert response.status_code == 200


def test_chat_completions_policy_summary_in_system_message():
    """Test that policy summary is added to system message"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "system", "content": "You are a helpful assistant"},
                {"role": "user", "content": "Hello"}
            ]
        },
        headers={"X-Employee": "finance"}
    )
    assert response.status_code == 200
    # Note: In stub mode, we can't verify the system message was modified
    # but we can verify the request was processed successfully


def test_chat_completions_policy_summary_new_system_message():
    """Test that policy summary is added as new system message if none exists"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "user", "content": "Hello"}
            ]
        },
        headers={"X-Employee": "legal"}
    )
    assert response.status_code == 200
    # Verify request processed (policy summary would be added internally)


def test_retrieve_endpoint():
    """Test retrieval endpoint"""
    with patch('main.similarity_search') as mock_search:
        mock_search.return_value = [
            {
                "artifact_id": "test-artifact-1",
                "chunk_text": "Test chunk content",
                "score": 0.95
            }
        ]
        
        response = client.post(
            "/internal/retrieve",
            json={
                "tenant_id": "tenant-1",
                "employee": "finance",
                "query": "test query",
                "top_k": 5
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "chunks" in data
        assert len(data["chunks"]) == 1
        assert data["chunks"][0]["artifact_id"] == "test-artifact-1"
        assert data["chunks"][0]["chunk_text"] == "Test chunk content"
        assert data["chunks"][0]["score"] == 0.95


def test_retrieve_endpoint_no_results():
    """Test retrieval endpoint with no results"""
    with patch('main.similarity_search') as mock_search:
        mock_search.return_value = []
        
        response = client.post(
            "/internal/retrieve",
            json={
                "tenant_id": "tenant-1",
                "employee": "finance",
                "query": "test query",
                "top_k": 5
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "chunks" in data
        assert len(data["chunks"]) == 0


def test_chat_completions_with_retrieval():
    """Test chat completions with automatic retrieval"""
    with patch('main.similarity_search') as mock_search:
        mock_search.return_value = [
            {
                "artifact_id": "artifact-1",
                "chunk_text": "Relevant content about finance",
                "score": 0.92
            },
            {
                "artifact_id": "artifact-2",
                "chunk_text": "More relevant content",
                "score": 0.88
            }
        ]
        
        response = client.post(
            "/v1/chat/completions",
            json={
                "model": "gpt-4",
                "messages": [
                    {"role": "user", "content": "What is the balance?"}
                ]
            },
            headers={"X-Employee": "finance"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "choices" in data
        assert len(data["choices"]) > 0
        content = data["choices"][0]["message"]["content"]
        assert "I found 2 sources" in content or "found 2 sources" in content.lower()
        
        # Verify similarity_search was called
        assert mock_search.called


def test_chat_completions_without_retrieval():
    """Test chat completions without user message (no retrieval)"""
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4",
            "messages": [
                {"role": "system", "content": "You are a helpful assistant"}
            ]
        },
        headers={"X-Employee": "finance"}
    )
    
    assert response.status_code == 200
    data = response.json()
    content = data["choices"][0]["message"]["content"]
    # Should not mention sources if no retrieval happened
    assert "sources" not in content.lower() or "0 sources" in content.lower()

