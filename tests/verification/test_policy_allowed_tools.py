"""
Policy Allowed Tools Verification Tests

Tests that verify enforcement of allowed_tools in policies:
- Requests with allowed tools succeed (200)
- Requests with disallowed tools are rejected (403)
"""
import pytest
import os
import sys
import requests
from typing import List, Dict

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# Configuration from environment
PIPELINES_GATEWAY_URL = os.getenv("PIPELINES_GATEWAY_URL", "http://localhost:8000")

# Employee policies to test
EMPLOYEES = ["finance", "legal", "commercialista", "banking"]


def get_allowed_tools_for_employee(employee: str) -> List[str]:
    """
    Get allowed tools for an employee from their policy.
    This is a helper that reads the policy file.
    """
    import yaml
    from pathlib import Path
    
    policy_path = Path(__file__).parent.parent.parent / "policies" / f"{employee}.yaml"
    
    if not policy_path.exists():
        return []
    
    with open(policy_path, 'r') as f:
        policy = yaml.safe_load(f)
        return policy.get("allowed_tools", [])


@pytest.mark.verification
class TestPolicyAllowedTools:
    """Policy allowed tools enforcement tests"""
    
    @pytest.mark.parametrize("employee", EMPLOYEES)
    def test_01_allowed_tool_succeeds(self, employee):
        """Test that a request with an allowed tool succeeds (200)"""
        allowed_tools = get_allowed_tools_for_employee(employee)
        
        if not allowed_tools:
            pytest.skip(f"No allowed tools defined for {employee}")
        
        # Use the first allowed tool
        allowed_tool = allowed_tools[0]
        
        response = requests.post(
            f"{PIPELINES_GATEWAY_URL}/v1/chat/completions",
            json={
                "model": "gpt-4",
                "messages": [
                    {"role": "user", "content": "Test message"}
                ],
                "requested_tools": [allowed_tool]
            },
            headers={
                "X-Employee": employee,
                "Content-Type": "application/json"
            },
            timeout=30
        )
        
        assert response.status_code == 200, \
            f"Request with allowed tool '{allowed_tool}' for {employee} should succeed. " \
            f"Got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "choices" in data, "Response should contain choices"
        
        print(f"✓ {employee}: Allowed tool '{allowed_tool}' accepted (200)")
    
    @pytest.mark.parametrize("employee", EMPLOYEES)
    def test_02_disallowed_tool_rejected(self, employee):
        """Test that a request with a disallowed tool is rejected (403)"""
        allowed_tools = get_allowed_tools_for_employee(employee)
        
        # Use a tool that is definitely not in the allowed list
        disallowed_tool = "unauthorized_tool_xyz123"
        
        # Make sure it's not accidentally in the allowed list
        if disallowed_tool in allowed_tools:
            disallowed_tool = "another_unauthorized_tool_abc456"
        
        response = requests.post(
            f"{PIPELINES_GATEWAY_URL}/v1/chat/completions",
            json={
                "model": "gpt-4",
                "messages": [
                    {"role": "user", "content": "Test message"}
                ],
                "requested_tools": [disallowed_tool]
            },
            headers={
                "X-Employee": employee,
                "Content-Type": "application/json"
            },
            timeout=30
        )
        
        assert response.status_code == 403, \
            f"Request with disallowed tool '{disallowed_tool}' for {employee} should be rejected (403). " \
            f"Got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "detail" in data, "Error response should contain 'detail'"
        assert "not allowed" in data["detail"].lower() or "forbidden" in data["detail"].lower(), \
            f"Error message should mention 'not allowed' or 'forbidden'. Got: {data['detail']}"
        
        print(f"✓ {employee}: Disallowed tool '{disallowed_tool}' rejected (403)")
    
    @pytest.mark.parametrize("employee", EMPLOYEES)
    def test_03_mixed_allowed_disallowed_rejected(self, employee):
        """Test that a request with mixed allowed and disallowed tools is rejected (403)"""
        allowed_tools = get_allowed_tools_for_employee(employee)
        
        if not allowed_tools:
            pytest.skip(f"No allowed tools defined for {employee}")
        
        allowed_tool = allowed_tools[0]
        disallowed_tool = "unauthorized_tool_mixed_test"
        
        if disallowed_tool in allowed_tools:
            disallowed_tool = "another_unauthorized_tool_mixed"
        
        response = requests.post(
            f"{PIPELINES_GATEWAY_URL}/v1/chat/completions",
            json={
                "model": "gpt-4",
                "messages": [
                    {"role": "user", "content": "Test message"}
                ],
                "requested_tools": [allowed_tool, disallowed_tool]
            },
            headers={
                "X-Employee": employee,
                "Content-Type": "application/json"
            },
            timeout=30
        )
        
        assert response.status_code == 403, \
            f"Request with mixed tools for {employee} should be rejected (403). " \
            f"Got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "detail" in data
        assert disallowed_tool in data["detail"], \
            f"Error message should mention the disallowed tool '{disallowed_tool}'"
        
        print(f"✓ {employee}: Mixed tools (allowed + disallowed) rejected (403)")
    
    @pytest.mark.parametrize("employee", EMPLOYEES)
    def test_04_no_tools_requested_succeeds(self, employee):
        """Test that a request with no tools succeeds (200)"""
        response = requests.post(
            f"{PIPELINES_GATEWAY_URL}/v1/chat/completions",
            json={
                "model": "gpt-4",
                "messages": [
                    {"role": "user", "content": "Test message"}
                ]
                # No requested_tools field
            },
            headers={
                "X-Employee": employee,
                "Content-Type": "application/json"
            },
            timeout=30
        )
        
        assert response.status_code == 200, \
            f"Request with no tools for {employee} should succeed. " \
            f"Got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "choices" in data
        
        print(f"✓ {employee}: No tools requested - succeeds (200)")
    
    @pytest.mark.parametrize("employee", EMPLOYEES)
    def test_05_empty_tools_list_succeeds(self, employee):
        """Test that a request with empty requested_tools list succeeds (200)"""
        response = requests.post(
            f"{PIPELINES_GATEWAY_URL}/v1/chat/completions",
            json={
                "model": "gpt-4",
                "messages": [
                    {"role": "user", "content": "Test message"}
                ],
                "requested_tools": []  # Empty list
            },
            headers={
                "X-Employee": employee,
                "Content-Type": "application/json"
            },
            timeout=30
        )
        
        assert response.status_code == 200, \
            f"Request with empty tools list for {employee} should succeed. " \
            f"Got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "choices" in data
        
        print(f"✓ {employee}: Empty tools list - succeeds (200)")
    
    def test_06_all_allowed_tools_succeed(self):
        """Test that requests with all allowed tools for each employee succeed"""
        for employee in EMPLOYEES:
            allowed_tools = get_allowed_tools_for_employee(employee)
            
            if not allowed_tools:
                continue  # Skip if no tools defined
            
            response = requests.post(
                f"{PIPELINES_GATEWAY_URL}/v1/chat/completions",
                json={
                    "model": "gpt-4",
                    "messages": [
                        {"role": "user", "content": "Test message"}
                    ],
                    "requested_tools": allowed_tools  # All allowed tools
                },
                headers={
                    "X-Employee": employee,
                    "Content-Type": "application/json"
                },
                timeout=30
            )
            
            assert response.status_code == 200, \
                f"Request with all allowed tools for {employee} should succeed. " \
                f"Got {response.status_code}: {response.text}"
            
            print(f"✓ {employee}: All {len(allowed_tools)} allowed tools accepted")

