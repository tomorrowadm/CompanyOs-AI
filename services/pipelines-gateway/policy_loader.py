"""
Policy loader with YAML validation
"""
import yaml
import os
from typing import Optional, Dict, List
from pathlib import Path
from pydantic import BaseModel, Field, field_validator
import logging

logger = logging.getLogger(__name__)


class Policy(BaseModel):
    """Policy model with validation"""
    employee_name: str = Field(..., description="Employee name/identifier")
    primary_model: str = Field(..., description="Primary model to use")
    fallback_models: List[str] = Field(default_factory=list, description="Fallback models")
    allowed_tools: List[str] = Field(default_factory=list, description="Allowed tools")
    max_context_tokens: int = Field(default=4096, gt=0, description="Maximum context tokens")

    @field_validator('fallback_models', 'allowed_tools')
    @classmethod
    def validate_list(cls, v):
        if not isinstance(v, list):
            return []
        return v

    @field_validator('max_context_tokens')
    @classmethod
    def validate_tokens(cls, v):
        if v <= 0:
            raise ValueError("max_context_tokens must be greater than 0")
        return v


class PolicyLoader:
    """Load and cache policies from YAML files"""
    
    def __init__(self, policies_dir: str = "policies"):
        self.policies_dir = Path(policies_dir)
        self._cache: Dict[str, Policy] = {}
        logger.info(f"PolicyLoader initialized with directory: {self.policies_dir}")

    def load_policy(self, employee: str) -> Optional[Policy]:
        """
        Load policy for an employee
        
        Args:
            employee: Employee identifier (e.g., 'finance', 'legal')
            
        Returns:
            Policy object or None if not found
        """
        # Check cache first
        if employee in self._cache:
            logger.debug(f"Policy for {employee} found in cache")
            return self._cache[employee]

        # Try to load from file
        policy_file = self.policies_dir / f"{employee}.yaml"
        
        if not policy_file.exists():
            logger.warning(f"Policy file not found: {policy_file}")
            return None

        try:
            with open(policy_file, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
            
            if not data:
                logger.error(f"Policy file {policy_file} is empty")
                return None

            policy = Policy(**data)
            self._cache[employee] = policy
            logger.info(f"Policy loaded for {employee}: primary_model={policy.primary_model}")
            return policy

        except yaml.YAMLError as e:
            logger.error(f"Error parsing YAML file {policy_file}: {e}")
            return None
        except Exception as e:
            logger.error(f"Error loading policy for {employee}: {e}")
            return None

    def clear_cache(self):
        """Clear the policy cache"""
        self._cache.clear()
        logger.debug("Policy cache cleared")

