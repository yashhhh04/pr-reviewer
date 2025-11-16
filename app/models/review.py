"""
Database models for storing PR review history.
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, JSON, Enum as SQLEnum
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func
import enum

Base = declarative_base()


class ReviewStatus(str, enum.Enum):
    """Review status enumeration."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class PRReview(Base):
    """Model for storing pull request review records."""
    
    __tablename__ = "pr_reviews"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # GitHub PR Information
    pr_url = Column(String(500), nullable=False, index=True)
    pr_number = Column(Integer, nullable=False)
    repository = Column(String(255), nullable=False)
    pr_title = Column(String(500))
    pr_author = Column(String(255))
    
    # Review Information
    status = Column(SQLEnum(ReviewStatus), default=ReviewStatus.PENDING, nullable=False)
    review_summary = Column(Text)
    total_issues = Column(Integer, default=0)
    review_data = Column(JSON)  # Complete review response from agent
    
    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Error handling
    error_message = Column(Text, nullable=True)
    
    def __repr__(self):
        return f"<PRReview(id={self.id}, pr_url={self.pr_url}, status={self.status})>"


class ReviewComment(Base):
    """Model for storing individual review comments/issues."""
    
    __tablename__ = "review_comments"
    
    id = Column(Integer, primary_key=True, index=True)
    review_id = Column(Integer, index=True)  # Foreign key to pr_reviews
    
    # Issue Details
    file_path = Column(String(500))
    line_number = Column(Integer, nullable=True)
    category = Column(String(100))  # Logic, Security, Performance, etc.
    severity = Column(String(50))  # CRITICAL, HIGH, MEDIUM, LOW
    
    # Issue Description
    issue_description = Column(Text, nullable=False)
    suggestion = Column(Text)
    code_example = Column(Text, nullable=True)
    
    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    def __repr__(self):
        return f"<ReviewComment(id={self.id}, severity={self.severity}, category={self.category})>"
