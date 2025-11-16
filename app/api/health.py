"""
API health check and status routes.
"""
from fastapi import APIRouter, status
from app.schemas.review import HealthCheckResponse, MessageResponse
from app.core.config import settings
from app.core.logger import logger
from app.services.github_service import GitHubService
from app.utils.database import engine

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """
    Health check endpoint to verify service status.
    
    Returns:
        Health status of the application and its dependencies
    """
    # Check GitHub connection
    github_connected = False
    try:
        github_service = GitHubService()
        github_connected = github_service.user is not None
    except Exception as e:
        logger.error(f"GitHub connection check failed: {e}")
    
    # Check Lyzr configuration
    lyzr_configured = bool(
        settings.lyzr_api_key and
        settings.lyzr_agent_id and
        settings.lyzr_user_id
    )
    
    # Check database connection
    database_connected = False
    try:
        with engine.connect() as conn:
            database_connected = True
    except Exception as e:
        logger.error(f"Database connection check failed: {e}")
    
    return HealthCheckResponse(
        status="healthy" if all([github_connected, lyzr_configured, database_connected]) else "degraded",
        version="1.0.0",
        github_connected=github_connected,
        lyzr_configured=lyzr_configured,
        database_connected=database_connected
    )


@router.get("/", response_model=MessageResponse)
async def root():
    """
    Root endpoint.
    
    Returns:
        Welcome message
    """
    return MessageResponse(
        message="PR Review Agent API",
        data={
            "version": "1.0.0",
            "docs": "/docs",
            "health": "/api/v1/health"
        }
    )
