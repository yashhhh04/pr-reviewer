"""
Pydantic schemas for request/response validation.
"""
from pydantic import BaseModel, Field, HttpUrl
from typing import Optional, List, Any
from datetime import datetime
from enum import Enum


class ReviewStatusEnum(str, Enum):
    """Review status enumeration for API."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class SeverityEnum(str, Enum):
    """Issue severity enumeration."""
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


# Request Schemas
class PRReviewRequest(BaseModel):
    """Request schema for initiating PR review."""
    pr_url: str = Field(..., description="GitHub Pull Request URL", example="https://github.com/owner/repo/pull/123")
    post_to_github: bool = Field(default=True, description="Whether to post review comments to GitHub")


class PRReviewByDetailsRequest(BaseModel):
    """Request schema for PR review by owner, repo, and number."""
    owner: str = Field(..., description="Repository owner")
    repo: str = Field(..., description="Repository name")
    pr_number: int = Field(..., description="Pull request number", gt=0)
    post_to_github: bool = Field(default=True, description="Whether to post review comments to GitHub")


# Response Schemas
class ReviewIssue(BaseModel):
    """Schema for individual review issue."""
    file: Optional[str] = Field(None, description="File path")
    line: Optional[int] = Field(None, description="Line number")
    category: str = Field(..., description="Issue category")
    severity: str = Field(..., description="Issue severity")
    issue: str = Field(..., description="Issue description")
    suggestion: Optional[str] = Field(None, description="Suggested fix")
    code_example: Optional[str] = Field(None, description="Code example for fix")


class PRMetadata(BaseModel):
    """Schema for PR metadata."""
    number: int
    title: str
    description: Optional[str]
    author: str
    state: str
    created_at: str
    updated_at: str
    url: str
    base_branch: str
    head_branch: str
    additions: int
    deletions: int
    changed_files: int


class ReviewResponse(BaseModel):
    """Schema for review analysis response."""
    review_id: int = Field(..., description="Database ID of the review")
    pr_url: str = Field(..., description="GitHub PR URL")
    status: ReviewStatusEnum = Field(..., description="Review status")
    summary: Optional[str] = Field(None, description="Review summary")
    total_issues: int = Field(default=0, description="Total number of issues found")
    issues: List[ReviewIssue] = Field(default_factory=list, description="List of issues")
    positive_feedback: Optional[str] = Field(None, description="Positive aspects of the PR")
    pr_metadata: Optional[PRMetadata] = Field(None, description="PR metadata")
    created_at: datetime
    completed_at: Optional[datetime] = None


class ReviewListItem(BaseModel):
    """Schema for review list item."""
    id: int
    pr_url: str
    pr_number: int
    repository: str
    pr_title: Optional[str]
    status: ReviewStatusEnum
    total_issues: int
    created_at: datetime
    completed_at: Optional[datetime]


class ReviewListResponse(BaseModel):
    """Schema for list of reviews."""
    total: int
    reviews: List[ReviewListItem]


class HealthCheckResponse(BaseModel):
    """Schema for health check response."""
    status: str
    version: str
    github_connected: bool
    lyzr_configured: bool
    database_connected: bool


class ErrorResponse(BaseModel):
    """Schema for error responses."""
    error: str
    detail: Optional[str] = None
    status_code: int


class MessageResponse(BaseModel):
    """Schema for simple message responses."""
    message: str
    data: Optional[Any] = None
