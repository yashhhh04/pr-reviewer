"""
GitHub webhook handler for real-time PR monitoring.
Automatically analyzes PRs when they are opened or updated.
"""
from fastapi import APIRouter, Request, HTTPException, BackgroundTasks, Header
from typing import Optional
import hmac
import hashlib

from app.core.config import settings
from app.core.logger import logger
from app.services.github_service import GitHubService
from app.services.lyzr_service import LyzrAgentService
from app.models.review import PRReview, ReviewComment, ReviewStatus
from app.utils.database import get_db_context
from datetime import datetime

router = APIRouter(prefix="/webhook", tags=["webhook"])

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


def verify_signature(payload_body: bytes, signature_header: str) -> bool:
    """
    Verify that the webhook payload came from GitHub.
    
    Args:
        payload_body: Raw request body
        signature_header: X-Hub-Signature-256 header value
    
    Returns:
        True if signature is valid, False otherwise
    """
    if not signature_header:
        return False
    
    hash_object = hmac.new(
        settings.github_webhook_secret.encode('utf-8'),
        msg=payload_body,
        digestmod=hashlib.sha256
    )
    expected_signature = "sha256=" + hash_object.hexdigest()
    
    return hmac.compare_digest(expected_signature, signature_header)


async def process_pr_review(pr_url: str, pr_number: int, repository: str):
    """
    Background task to process PR review.
    
    Args:
        pr_url: GitHub PR URL
        pr_number: PR number
        repository: Repository name (owner/repo)
    """
    logger.info(f"Background task: Processing PR review for {pr_url}")
    
    try:
        with get_db_context() as db:
            # Create review record
            review = PRReview(
                pr_url=pr_url,
                pr_number=pr_number,
                repository=repository,
                status=ReviewStatus.IN_PROGRESS
            )
            db.add(review)
            db.flush()
            
            logger.info(f"Created review record: {review.id}")
            
            # Parse repository
            owner, repo_name = repository.split("/")
            
            # Fetch PR from GitHub
            pr = get_github_service().get_pull_request(owner, repo_name, pr_number)
            pr_metadata = get_github_service().get_pr_metadata(pr)
            
            # Update review with PR metadata
            review.pr_title = pr_metadata["title"]
            review.pr_author = pr_metadata["author"]
            db.flush()
            
            # Get PR diff and files
            pr_diff = get_github_service().get_pr_diff(pr)
            pr_files = get_github_service().get_pr_files(pr)
            
            logger.info(f"Fetched PR data: {len(pr_files)} files")
            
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
            
            db.flush()
            
            logger.info(f"Analysis completed: {len(issues)} issues found")
            
            # Post to GitHub automatically
            try:
                get_github_service().post_review_summary(
                    pr, 
                    issues, 
                    analysis_result.get("summary", "")
                )
                logger.info("Posted review to GitHub automatically via webhook")
            except Exception as e:
                logger.error(f"Error posting to GitHub: {e}")
    
    except Exception as e:
        logger.error(f"Error processing PR review: {e}", exc_info=True)
        try:
            with get_db_context() as db:
                review.status = ReviewStatus.FAILED
                review.error_message = str(e)
                db.flush()
        except:
            pass


@router.post("/github")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: Optional[str] = Header(None),
    x_github_event: Optional[str] = Header(None)
):
    """
    Handle GitHub webhook events for pull requests.
    
    Automatically analyzes PRs when:
    - A new PR is opened
    - An existing PR is updated/synchronized
    - New commits are pushed to a PR
    
    Args:
        request: FastAPI request object
        background_tasks: Background task runner
        x_hub_signature_256: GitHub signature for verification
        x_github_event: GitHub event type
    
    Returns:
        Response acknowledging receipt
    """
    # Get raw body for signature verification
    body = await request.body()
    
    # Verify signature
    if not verify_signature(body, x_hub_signature_256):
        logger.warning("Invalid webhook signature")
        raise HTTPException(status_code=401, detail="Invalid signature")
    
    # Parse JSON payload
    payload = await request.json()
    
    logger.info(f"Received GitHub webhook event: {x_github_event}")
    
    # Handle pull request events
    if x_github_event == "pull_request":
        action = payload.get("action")
        
        # Only process relevant actions
        if action in ["opened", "synchronize", "reopened"]:
            pr = payload.get("pull_request", {})
            repository = payload.get("repository", {})
            
            pr_number = pr.get("number")
            pr_url = pr.get("html_url")
            repo_full_name = repository.get("full_name")
            pr_title = pr.get("title")
            pr_author = pr.get("user", {}).get("login")
            
            logger.info(
                f"PR Event: {action} - PR #{pr_number} in {repo_full_name} "
                f"by {pr_author}"
            )
            
            # Add background task to process the review
            background_tasks.add_task(
                process_pr_review,
                pr_url,
                pr_number,
                repo_full_name
            )
            
            return {
                "status": "accepted",
                "message": f"PR #{pr_number} queued for review",
                "action": action,
                "pr_url": pr_url
            }
        else:
            logger.info(f"Ignoring PR action: {action}")
            return {
                "status": "ignored",
                "message": f"PR action '{action}' not processed",
                "action": action
            }
    
    # Handle pull request review events (optional)
    elif x_github_event == "pull_request_review":
        logger.info("Received pull request review event (not processed)")
        return {
            "status": "ignored",
            "message": "Pull request review events are not processed"
        }
    
    # Handle ping event (GitHub sends this when webhook is first created)
    elif x_github_event == "ping":
        logger.info("Received ping event from GitHub")
        return {
            "status": "success",
            "message": "Webhook is configured correctly",
            "zen": payload.get("zen", "")
        }
    
    else:
        logger.info(f"Ignoring unsupported event: {x_github_event}")
        return {
            "status": "ignored",
            "message": f"Event type '{x_github_event}' is not supported"
        }


@router.get("/test")
async def test_webhook():
    """
    Test endpoint to verify webhook route is accessible.
    
    Returns:
        Status information
    """
    return {
        "status": "ready",
        "message": "Webhook endpoint is operational",
        "webhook_url": "/webhook/github",
        "supported_events": [
            "pull_request (opened, synchronize, reopened)",
            "ping"
        ]
    }
