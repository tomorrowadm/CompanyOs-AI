"""
Pydantic models for OpenAI-compatible API
"""
from typing import List, Optional, Literal, Union, Any, Dict
from pydantic import BaseModel, Field
from datetime import datetime
import uuid


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class Tool(BaseModel):
    type: str
    function: Optional[dict] = Field(default=None, description="Function definition")


class ChatCompletionRequest(BaseModel):
    model: str = Field(..., description="Model identifier")
    messages: List[Message] = Field(..., description="List of messages")
    stream: Optional[bool] = Field(default=False, description="Stream response (not supported yet)")
    temperature: Optional[float] = Field(default=1.0, ge=0, le=2)
    max_tokens: Optional[int] = Field(default=None, gt=0)
    tools: Optional[List[Tool]] = Field(default=None, description="List of tools available")
    tool_choice: Optional[Union[str, dict]] = Field(default=None, description="Tool choice strategy")
    requested_tools: Optional[List[str]] = Field(default=None, description="List of requested tool names (MVP format)")


class ChoiceMessage(BaseModel):
    role: str
    content: str


class Choice(BaseModel):
    index: int
    message: ChoiceMessage
    finish_reason: str = "stop"


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class RetrieveRequest(BaseModel):
    """Request model for retrieval"""
    tenant_id: str = Field(..., description="Tenant identifier")
    employee: str = Field(..., description="Employee identifier")
    query: str = Field(..., description="Search query")
    top_k: int = Field(default=5, ge=1, le=50, description="Number of results")


class RetrievedChunk(BaseModel):
    """Retrieved chunk model"""
    artifact_id: str
    chunk_text: str
    score: float
    tenant_id: str  # Added for tenant isolation verification


class RetrieveResponse(BaseModel):
    """Response model for retrieval"""
    chunks: List[RetrievedChunk]


class ChatCompletionResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: List[Choice]
    usage: Optional[Usage] = None


class ApprovalRequestCreate(BaseModel):
    """Request model for creating approval request"""
    tenant_id: str = Field(..., description="Tenant identifier")
    employee: str = Field(..., description="Employee identifier")
    action: str = Field(..., description="Action type/name")
    payload: Dict[str, Any] = Field(..., description="Request payload")
    created_by: Optional[str] = Field(default=None, description="User who created the request")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Additional metadata")


class ApprovalRequestResponse(BaseModel):
    """Response model for approval request"""
    id: str
    tenant_id: str
    employee: str
    action: str
    payload_hash: str
    status: str
    created_at: str
    created_by: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

