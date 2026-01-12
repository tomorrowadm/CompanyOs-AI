"""
Pipelines Gateway Service
FastAPI application with OpenAI-compatible chat completions
"""
import logging
import uuid
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, Request, Header, HTTPException, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from models import (
    ChatCompletionRequest, ChatCompletionResponse, Choice, ChoiceMessage, Usage, Message,
    RetrieveRequest, RetrieveResponse, RetrievedChunk,
    ApprovalRequestCreate, ApprovalRequestResponse
)
from policy_loader import PolicyLoader, Policy
from embedding import generate_embedding
from database import similarity_search
from approval_db import create_approval_request, get_approval_request

# Configure logging with custom formatter
class CorrelationFormatter(logging.Formatter):
    """Custom formatter that handles correlation_id"""
    def format(self, record):
        if not hasattr(record, 'correlation_id'):
            record.correlation_id = 'N/A'
        return super().format(record)

# Setup logger
logger = logging.getLogger(__name__)
handler = logging.StreamHandler()
formatter = CorrelationFormatter('%(asctime)s - %(name)s - %(levelname)s - [%(correlation_id)s] - %(message)s')
handler.setFormatter(formatter)
logger.addHandler(handler)
logger.setLevel(logging.INFO)

# Initialize FastAPI app
app = FastAPI(
    title="Pipelines Gateway",
    description="Gateway for pipeline orchestration with OpenAI-compatible API",
    version="0.1.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize policy loader
# In production, this should be configurable via environment variable
import os
POLICIES_DIR = os.getenv("POLICIES_DIR", "policies")
policy_loader = PolicyLoader(policies_dir=POLICIES_DIR)


def get_correlation_id(request: Request) -> str:
    """Extract or generate correlation ID from request"""
    correlation_id = request.headers.get("X-Correlation-ID")
    if not correlation_id:
        correlation_id = str(uuid.uuid4())
    return correlation_id


def validate_tools(request: ChatCompletionRequest, policy: Policy) -> None:
    """
    Validate that requested tools are allowed by policy.
    
    Supports two formats:
    1. MVP format: requested_tools: ["toolA", "toolB"]
    2. OpenAI format: tools and tool_choice
    
    Raises HTTPException with 403 if tools are not allowed.
    """
    # If no tools are allowed by policy, reject any tool requests
    if not policy.allowed_tools:
        if (request.requested_tools and len(request.requested_tools) > 0) or \
           request.tools or \
           (request.tool_choice and request.tool_choice not in ["none", "auto"]):
            logger.warning("Tools requested but policy allows no tools")
            raise HTTPException(
                status_code=403,
                detail="Tools are not allowed by this policy"
            )
        return
    
    # Collect all requested tool names
    requested_tools = []
    
    # MVP format: requested_tools field
    if request.requested_tools:
        requested_tools.extend(request.requested_tools)
    
    # OpenAI format: tools list
    if request.tools:
        for tool in request.tools:
            if tool.function and isinstance(tool.function, dict) and "name" in tool.function:
                requested_tools.append(tool.function["name"])
    
    # OpenAI format: tool_choice
    if request.tool_choice:
        if isinstance(request.tool_choice, str):
            # If tool_choice is a tool name (not "none", "auto", "required"), validate it
            if request.tool_choice not in ["none", "auto", "required"]:
                requested_tools.append(request.tool_choice)
        elif isinstance(request.tool_choice, dict):
            # Handle structured tool_choice
            if request.tool_choice.get("type") == "function":
                function_spec = request.tool_choice.get("function", {})
                if isinstance(function_spec, dict) and "name" in function_spec:
                    requested_tools.append(function_spec["name"])
    
    # Remove duplicates
    requested_tools = list(set(requested_tools))
    
    # Check if any requested tool is not allowed
    if requested_tools:
        disallowed_tools = [tool for tool in requested_tools if tool not in policy.allowed_tools]
        if disallowed_tools:
            logger.warning(
                f"Requested tools not allowed: {disallowed_tools}. "
                f"Allowed tools: {policy.allowed_tools}"
            )
            raise HTTPException(
                status_code=403,
                detail=f"Tools not allowed by policy: {', '.join(disallowed_tools)}. "
                       f"Allowed tools: {', '.join(policy.allowed_tools)}"
            )


def create_policy_summary(policy: Policy) -> str:
    """
    Create a policy summary string (no sensitive data) to prepend to system message.
    
    Returns:
        Policy summary string
    """
    summary_parts = [
        f"Policy: {policy.employee_name}",
        f"Primary Model: {policy.primary_model}",
    ]
    
    if policy.fallback_models:
        summary_parts.append(f"Fallback Models: {', '.join(policy.fallback_models)}")
    
    if policy.allowed_tools:
        summary_parts.append(f"Allowed Tools: {', '.join(policy.allowed_tools)}")
    else:
        summary_parts.append("Allowed Tools: none")
    
    summary_parts.append(f"Max Context Tokens: {policy.max_context_tokens}")
    
    return " | ".join(summary_parts)


@app.middleware("http")
async def add_correlation_id(request: Request, call_next):
    """Middleware to add correlation ID to request state and logs"""
    correlation_id = get_correlation_id(request)
    request.state.correlation_id = correlation_id
    
    # Override log record factory to include correlation_id
    old_factory = logging.getLogRecordFactory()
    
    def record_factory(*args, **kwargs):
        record = old_factory(*args, **kwargs)
        # Try to get correlation_id from request state if available
        if hasattr(request.state, 'correlation_id'):
            record.correlation_id = request.state.correlation_id
        else:
            record.correlation_id = correlation_id
        return record
    
    logging.setLogRecordFactory(record_factory)
    
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = correlation_id
    return response


@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy", "service": "pipelines-gateway"}


@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": "Pipelines Gateway Service", "status": "running"}


@app.get("/v1/models")
async def list_models():
    """OpenAI-compatible models endpoint"""
    return {
        "object": "list",
        "data": [
            {
                "id": "gpt-4",
                "object": "model",
                "created": 1677610602,
                "owned_by": "openai"
            },
            {
                "id": "gpt-3.5-turbo",
                "object": "model",
                "created": 1677649963,
                "owned_by": "openai"
            }
        ]
    }


@app.post("/internal/retrieve", response_model=RetrieveResponse)
async def retrieve(
    request: RetrieveRequest,
    http_request: Request,
    x_tenant: Optional[str] = Header(None, alias="X-Tenant")
):
    """
    Internal endpoint for similarity search/retrieval
    
    Performs similarity search on artifact_chunks filtered by tenant_id and employee.
    
    For tenant isolation: validates that X-Tenant header matches request.tenant_id.
    """
    correlation_id = getattr(http_request.state, 'correlation_id', str(uuid.uuid4()))
    
    # Tenant context validation (MVP)
    if x_tenant and x_tenant != request.tenant_id:
        logger.error(
            f"Tenant mismatch - header: {x_tenant}, body: {request.tenant_id}, "
            f"correlation_id: {correlation_id}"
        )
        raise HTTPException(
            status_code=403,
            detail=f"Tenant mismatch: header X-Tenant={x_tenant} does not match request tenant_id={request.tenant_id}"
        )
    
    logger.info(
        f"Retrieval request - tenant: {request.tenant_id}, "
        f"employee: {request.employee}, query: {request.query[:50]}..."
    )
    
    # Generate embedding for query
    query_embedding = generate_embedding(request.query)
    
    # Perform similarity search
    chunks = similarity_search(
        query_embedding=query_embedding,
        tenant_id=request.tenant_id,
        employee=request.employee,
        top_k=request.top_k
    )
    
    # Convert to response format
    retrieved_chunks = [
        RetrievedChunk(
            artifact_id=chunk["artifact_id"],
            chunk_text=chunk["chunk_text"],
            score=chunk["score"],
            tenant_id=chunk["tenant_id"]
        )
        for chunk in chunks
    ]
    
    logger.info(
        f"Retrieval response - found {len(retrieved_chunks)} chunks, "
        f"correlation_id: {correlation_id}"
    )
    
    return RetrieveResponse(chunks=retrieved_chunks)


@app.post("/internal/approval_requests", response_model=ApprovalRequestResponse, status_code=status.HTTP_201_CREATED)
async def create_approval_request_endpoint(
    request: ApprovalRequestCreate,
    http_request: Request
):
    """
    Internal endpoint for creating approval requests.
    
    Creates a persistent approval request in the database.
    """
    correlation_id = getattr(http_request.state, 'correlation_id', str(uuid.uuid4()))
    
    logger.info(
        f"Approval request - tenant: {request.tenant_id}, employee: {request.employee}, "
        f"action: {request.action}, correlation_id: {correlation_id}"
    )
    
    try:
        # Create approval request in database
        approval = create_approval_request(
            tenant_id=request.tenant_id,
            employee=request.employee,
            action=request.action,
            payload=request.payload,
            created_by=request.created_by,
            metadata=request.metadata
        )
        
        logger.info(f"Created approval request {approval['id']} for tenant {request.tenant_id}")
        
        return ApprovalRequestResponse(**approval)
        
    except Exception as e:
        logger.error(f"Error creating approval request: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create approval request: {str(e)}"
        )


@app.get("/internal/approval_requests/{request_id}", response_model=ApprovalRequestResponse)
async def get_approval_request_endpoint(
    request_id: str,
    http_request: Request
):
    """
    Get an approval request by ID.
    """
    correlation_id = getattr(http_request.state, 'correlation_id', str(uuid.uuid4()))
    
    logger.info(f"Getting approval request {request_id}, correlation_id: {correlation_id}")
    
    try:
        approval = get_approval_request(request_id)
        
        if not approval:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Approval request {request_id} not found"
            )
        
        return ApprovalRequestResponse(**approval)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting approval request {request_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get approval request: {str(e)}"
        )


@app.post("/v1/chat/completions")
async def chat_completions(
    request: ChatCompletionRequest,
    http_request: Request,
    x_employee: Optional[str] = Header(None, alias="X-Employee"),
    x_tenant_id: Optional[str] = Header(None, alias="X-Tenant-ID")
):
    """
    OpenAI-compatible chat completions endpoint
    
    Requires X-Employee header to select policy
    """
    correlation_id = getattr(http_request.state, 'correlation_id', str(uuid.uuid4()))
    
    logger.info(
        f"Chat completion request - employee: {x_employee}, "
        f"model: {request.model}, messages: {len(request.messages)}"
    )

    # Validate X-Employee header
    if not x_employee:
        logger.error("Missing X-Employee header")
        raise HTTPException(
            status_code=400,
            detail="X-Employee header is required"
        )

    # Load policy for employee
    policy = policy_loader.load_policy(x_employee)
    if not policy:
        logger.error(f"Policy not found for employee: {x_employee}")
        raise HTTPException(
            status_code=404,
            detail=f"Policy not found for employee: {x_employee}"
        )

    # Validate tools against policy
    validate_tools(request, policy)

    # Check if there's a user message for automatic retrieval
    user_messages = [msg for msg in request.messages if msg.role == "user"]
    retrieved_chunks = []
    
    if user_messages:
        # Get the last user message as query
        user_query = user_messages[-1].content
        
        # Extract tenant_id from header or use default
        tenant_id = x_tenant_id or "default"  # For MVP, default tenant if not provided
        
        logger.info(f"Performing automatic retrieval for query: {user_query[:50]}...")
        
        # Generate embedding and search
        query_embedding = generate_embedding(user_query)
        retrieved_chunks = similarity_search(
            query_embedding=query_embedding,
            tenant_id=tenant_id,
            employee=x_employee,
            top_k=5
        )
        
        logger.info(f"Retrieved {len(retrieved_chunks)} chunks for automatic retrieval")
    
    # Add policy summary to system message (prepend)
    policy_summary = create_policy_summary(policy)
    
    # Build system message with policy and sources
    system_content_parts = [f"[{policy_summary}]"]
    
    if retrieved_chunks:
        system_content_parts.append("\n\nSOURCES:")
        for idx, chunk in enumerate(retrieved_chunks, 1):
            system_content_parts.append(
                f"\n[{idx}] Artifact ID: {chunk['artifact_id']}\n"
                f"Content: {chunk['chunk_text'][:200]}..."  # Truncate for system message
            )
    
    system_content = "\n".join(system_content_parts)
    
    # Find or create system message
    messages_with_policy = request.messages.copy()
    system_message_found = False
    
    for i, msg in enumerate(messages_with_policy):
        if msg.role == "system":
            # Prepend policy summary and sources to existing system message
            messages_with_policy[i] = Message(
                role="system",
                content=f"{system_content}\n\n{msg.content}"
            )
            system_message_found = True
            break
    
    if not system_message_found:
        # Add new system message with policy summary and sources at the beginning
        messages_with_policy.insert(0, Message(
            role="system",
            content=system_content
        ))

    # Select model based on policy
    # For now, use primary_model (stub implementation)
    selected_model = policy.primary_model
    
    # If requested model is in fallback, use it
    if request.model in policy.fallback_models:
        selected_model = request.model
        logger.info(f"Using fallback model: {selected_model}")

    # Generate stub response with sources count
    num_sources = len(retrieved_chunks)
    if num_sources > 0:
        response_text = f"Stub response from {x_employee} using {selected_model}. I found {num_sources} sources."
    else:
        response_text = f"Stub response from {x_employee} using {selected_model}"
    
    # Create response
    response = ChatCompletionResponse(
        id=f"chatcmpl-{uuid.uuid4().hex[:8]}",
        object="chat.completion",
        created=int(datetime.utcnow().timestamp()),
        model=selected_model,
        choices=[
            Choice(
                index=0,
                message=ChoiceMessage(
                    role="assistant",
                    content=response_text
                ),
                finish_reason="stop"
            )
        ],
        usage=Usage(
            prompt_tokens=10,  # Stub value
            completion_tokens=5,  # Stub value
            total_tokens=15  # Stub value
        )
    )

    logger.info(
        f"Chat completion response - employee: {x_employee}, "
        f"model: {selected_model}, correlation_id: {correlation_id}"
    )

    return response


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
