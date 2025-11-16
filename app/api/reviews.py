"""
API routes for PR review operations.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime

from app.schemas.review import (
    PRReviewRequest,
    PRReviewByDetailsRequest,
    ReviewResponse,
    ReviewListResponse,
    ReviewListItem,
    ReviewIssue,
    PRMetadata
)
from app.models.review import PRReview, ReviewComment, ReviewStatus
from app.services.github_service import GitHubService
from app.services.lyzr_service import LyzrAgentService
from app.utils.database import get_db
from app.core.logger import logger

router = APIRouter(prefix="/api/v1/reviews", tags=["reviews"])

# Initialize services lazily to avoid startup issues
github_service = None
lyzr_service = None

def get_github_service():
    """Lazy load GitHub service."""
    global github_service
    if github_service is None:
        github_service = GitHubService()
    return github_service

def get_lyzr_service():
    """Lazy load Lyzr service."""
    global lyzr_service
    if lyzr_service is None:
        lyzr_service = LyzrAgentService()
    return lyzr_service


@router.post("/analyze", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
async def analyze_pr(
    request: PRReviewRequest,
    db: Session = Depends(get_db)
):
    """
    Analyze a GitHub pull request and generate review comments.
    
    Args:
        request: PR review request with PR URL
        db: Database session
    
    Returns:
        Review response with analysis results
    """
    logger.info(f"Starting PR analysis for: {request.pr_url}")
    
    try:
        # Parse PR URL
        owner, repo_name, pr_number = get_github_service().parse_pr_url(request.pr_url)
        
        # Create review record
        review = PRReview(
            pr_url=request.pr_url,
            pr_number=pr_number,
            repository=f"{owner}/{repo_name}",
            status=ReviewStatus.IN_PROGRESS
        )
        db.add(review)
        db.commit()
        db.refresh(review)
        
        logger.info(f"Created review record: {review.id}")
        
        # Fetch PR from GitHub
        pr = get_github_service().get_pull_request(owner, repo_name, pr_number)
        pr_metadata = get_github_service().get_pr_metadata(pr)
        
        # Update review with PR metadata
        review.pr_title = pr_metadata["title"]
        review.pr_author = pr_metadata["author"]
        db.commit()
        
        # Get PR diff and files
        pr_diff = get_github_service().get_pr_diff(pr)
        pr_files = get_github_service().get_pr_files(pr)
        
        logger.info(f"Fetched PR data: {len(pr_files)} files, {pr_metadata['changed_files']} changes")
        
        # Analyze with Lyzr Agent
        analysis_result = get_lyzr_service().analyze_code(pr_metadata, pr_diff, pr_files)
        
        # Parse review comments
        issues = get_lyzr_service().parse_review_comments(analysis_result)
        
        # Update review record
        review.status = ReviewStatus.COMPLETED
        review.review_summary = analysis_result.get("summary", "")
        review.total_issues = len(issues)
        review.review_data = analysis_result
        review.completed_at = datetime.utcnow()
        
        # Save individual issues
        for issue in issues:
            comment = ReviewComment(
                review_id=review.id,
                file_path=issue.get("file"),
                line_number=issue.get("line"),
                category=issue.get("category", "General"),
                severity=issue.get("severity", "MEDIUM"),
                issue_description=issue.get("issue", ""),
                suggestion=issue.get("suggestion"),
                code_example=issue.get("code_example")
            )
            db.add(comment)
        
        db.commit()
        db.refresh(review)
        
        logger.info(f"Analysis completed: {len(issues)} issues found")
        
        # Post to GitHub if requested
        if request.post_to_github:
            try:
                get_github_service().post_review_summary(pr, issues, analysis_result.get("summary", ""))
                logger.info("Posted review to GitHub")
            except Exception as e:
                logger.error(f"Error posting to GitHub: {e}")
                # Don't fail the whole request if posting fails
        
        # Prepare response
        response = ReviewResponse(
            review_id=review.id,
            pr_url=review.pr_url,
            status=review.status.value,
            summary=review.review_summary,
            total_issues=review.total_issues,
            issues=[ReviewIssue(**issue) for issue in issues],
            positive_feedback=analysis_result.get("positive_feedback"),
            pr_metadata=PRMetadata(**pr_metadata),
            created_at=review.created_at,
            completed_at=review.completed_at
        )
        
        return response
    
    except ValueError as e:
        logger.error(f"Invalid PR URL: {e}")
        if 'review' in locals():
            review.status = ReviewStatus.FAILED
            review.error_message = str(e)
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid PR URL: {str(e)}"
        )
    
    except Exception as e:
        logger.error(f"Error analyzing PR: {e}", exc_info=True)
        if 'review' in locals():
            review.status = ReviewStatus.FAILED
            review.error_message = str(e)
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error analyzing PR: {str(e)}"
        )


@router.post("/analyze-by-details", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
async def analyze_pr_by_details(
    request: PRReviewByDetailsRequest,
    db: Session = Depends(get_db)
):
    """
    Analyze a GitHub PR by owner, repo, and PR number.
    
    Args:
        request: PR review request with owner, repo, and PR number
        db: Database session
    
    Returns:
        Review response with analysis results
    """
    pr_url = f"https://github.com/{request.owner}/{request.repo}/pull/{request.pr_number}"
    
    # Convert to standard request and use the main analyze endpoint
    standard_request = PRReviewRequest(
        pr_url=pr_url,
        post_to_github=request.post_to_github
    )
    
    return await analyze_pr(standard_request, db)


@router.get("/{review_id}", response_model=ReviewResponse)
async def get_review(review_id: int, db: Session = Depends(get_db)):
    """
    Get a specific review by ID.
    
    Args:
        review_id: Review ID
        db: Database session
    
    Returns:
        Review response
    """
    review = db.query(PRReview).filter(PRReview.id == review_id).first()
    
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review with ID {review_id} not found"
        )
    
    # Get associated comments
    comments = db.query(ReviewComment).filter(ReviewComment.review_id == review_id).all()
    
    issues = [
        ReviewIssue(
            file=comment.file_path,
            line=comment.line_number,
            category=comment.category,
            severity=comment.severity,
            issue=comment.issue_description,
            suggestion=comment.suggestion,
            code_example=comment.code_example
        )
        for comment in comments
    ]
    
    response = ReviewResponse(
        review_id=review.id,
        pr_url=review.pr_url,
        status=review.status.value,
        summary=review.review_summary,
        total_issues=review.total_issues,
        issues=issues,
        positive_feedback=review.review_data.get("positive_feedback") if review.review_data else None,
        pr_metadata=None,  # Could fetch from review_data if stored
        created_at=review.created_at,
        completed_at=review.completed_at
    )
    
    return response


@router.get("", response_model=ReviewListResponse)
async def list_reviews(
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """
    List all reviews with pagination.
    
    Args:
        skip: Number of records to skip
        limit: Maximum number of records to return
        db: Database session
    
    Returns:
        List of reviews
    """
    total = db.query(PRReview).count()
    reviews = db.query(PRReview).order_by(PRReview.created_at.desc()).offset(skip).limit(limit).all()
    
    review_items = [
        ReviewListItem(
            id=review.id,
            pr_url=review.pr_url,
            pr_number=review.pr_number,
            repository=review.repository,
            pr_title=review.pr_title,
            status=review.status.value,
            total_issues=review.total_issues,
            created_at=review.created_at,
            completed_at=review.completed_at
        )
        for review in reviews
    ]
    
    return ReviewListResponse(total=total, reviews=review_items)


@router.delete("/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_review(review_id: int, db: Session = Depends(get_db)):
    """
    Delete a review by ID.
    
    Args:
        review_id: Review ID
        db: Database session
    """
    review = db.query(PRReview).filter(PRReview.id == review_id).first()
    
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review with ID {review_id} not found"
        )
    
    # Delete associated comments
    db.query(ReviewComment).filter(ReviewComment.review_id == review_id).delete()
    
    # Delete review
    db.delete(review)
    db.commit()
    
    logger.info(f"Deleted review: {review_id}")
