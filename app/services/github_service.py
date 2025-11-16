"""
GitHub service for interacting with GitHub API.
Handles fetching PR data, diffs, and posting review comments.
"""
from __future__ import annotations
from typing import Dict, List, Optional, Any
from github import Github, GithubException, Auth
import re

from app.core.config import settings
from app.core.logger import logger


class GitHubService:
    """Service for GitHub API operations."""
    
    def __init__(self):
        """Initialize GitHub client with authentication token."""
        auth = Auth.Token(settings.github_token)
        self.client = Github(auth=auth)
        self.user = self.client.get_user()
        logger.info(f"GitHub service initialized for user: {self.user.login}")
    
    def parse_pr_url(self, pr_url: str) -> tuple[str, str, int]:
        """
        Parse GitHub PR URL to extract owner, repo, and PR number.
        
        Args:
            pr_url: GitHub PR URL (e.g., https://github.com/owner/repo/pull/123)
        
        Returns:
            Tuple of (owner, repo_name, pr_number)
        
        Raises:
            ValueError: If URL format is invalid
        """
        pattern = r"github\.com/([^/]+)/([^/]+)/pull/(\d+)"
        match = re.search(pattern, pr_url)
        
        if not match:
            raise ValueError(
                f"Invalid GitHub PR URL format: {pr_url}. "
                "Expected: https://github.com/owner/repo/pull/123"
            )
        
        owner, repo_name, pr_number = match.groups()
        return owner, repo_name, int(pr_number)
    
    def get_pull_request(self, owner: str, repo_name: str, pr_number: int) -> Any:
        """
        Get pull request object from GitHub.
        
        Args:
            owner: Repository owner
            repo_name: Repository name
            pr_number: Pull request number
        
        Returns:
            PullRequest object
        
        Raises:
            GithubException: If PR not found or access denied
        """
        try:
            repo = self.client.get_repo(f"{owner}/{repo_name}")
            pr = repo.get_pull(pr_number)
            logger.info(f"Fetched PR #{pr_number} from {owner}/{repo_name}")
            return pr
        except GithubException as e:
            logger.error(f"Error fetching PR: {e}")
            raise
    
    def get_pr_metadata(self, pr: Any) -> Dict[str, Any]:
        """
        Extract metadata from pull request.
        
        Args:
            pr: PullRequest object
        
        Returns:
            Dictionary containing PR metadata
        """
        return {
            "number": pr.number,
            "title": pr.title,
            "description": pr.body or "",
            "author": pr.user.login,
            "state": pr.state,
            "created_at": pr.created_at.isoformat(),
            "updated_at": pr.updated_at.isoformat(),
            "url": pr.html_url,
            "base_branch": pr.base.ref,
            "head_branch": pr.head.ref,
            "additions": pr.additions,
            "deletions": pr.deletions,
            "changed_files": pr.changed_files,
        }
    
    def get_pr_files(self, pr: Any) -> List[Dict[str, Any]]:
        """
        Get all changed files in the pull request.
        
        Args:
            pr: PullRequest object
        
        Returns:
            List of dictionaries containing file information
        """
        files = []
        for file in pr.get_files():
            files.append({
                "filename": file.filename,
                "status": file.status,  # added, removed, modified, renamed
                "additions": file.additions,
                "deletions": file.deletions,
                "changes": file.changes,
                "patch": file.patch if hasattr(file, 'patch') else None,
                "blob_url": file.blob_url,
            })
        
        logger.info(f"Fetched {len(files)} changed files from PR")
        return files
    
    def get_pr_diff(self, pr: Any, max_size: Optional[int] = None) -> str:
        """
        Get the complete diff for the pull request.
        
        Args:
            pr: PullRequest object
            max_size: Maximum diff size in lines (default: from settings)
        
        Returns:
            Complete diff as string
        """
        max_size = max_size or settings.max_diff_size
        
        files = self.get_pr_files(pr)
        diff_parts = []
        total_lines = 0
        
        for file in files:
            if file["patch"]:
                patch = file["patch"]
                lines = patch.split("\n")
                
                # Check if we exceed max size
                if total_lines + len(lines) > max_size:
                    logger.warning(
                        f"Diff size exceeds maximum of {max_size} lines. "
                        f"Truncating at {total_lines} lines."
                    )
                    break
                
                diff_parts.append(f"File: {file['filename']}")
                diff_parts.append(f"Status: {file['status']}")
                diff_parts.append(f"Changes: +{file['additions']} -{file['deletions']}")
                diff_parts.append("=" * 80)
                diff_parts.append(patch)
                diff_parts.append("\n")
                
                total_lines += len(lines)
        
        diff_text = "\n".join(diff_parts)
        logger.info(f"Generated diff with {total_lines} lines from {len(files)} files")
        return diff_text
    
    def post_review_comment(
        self,
        pr: Any,
        body: str,
        commit_id: Optional[str] = None,
        path: Optional[str] = None,
        line: Optional[int] = None
    ) -> None:
        """
        Post a review comment on the pull request.
        
        Args:
            pr: PullRequest object
            body: Comment text
            commit_id: Specific commit SHA (optional, uses latest if not provided)
            path: File path for inline comment (optional)
            line: Line number for inline comment (optional)
        """
        try:
            if path and line:
                # Post inline comment on specific line
                commit = pr.get_commits()[pr.commits - 1] if not commit_id else pr.get_commits().get_page(0)[0]
                pr.create_review_comment(
                    body=body,
                    commit=commit,
                    path=path,
                    line=line
                )
                logger.info(f"Posted inline comment on {path}:{line}")
            else:
                # Post general review comment
                pr.create_issue_comment(body)
                logger.info("Posted general PR comment")
        
        except GithubException as e:
            logger.error(f"Error posting review comment: {e}")
            raise
    
    def post_review_summary(
        self,
        pr: Any,
        review_comments: List[Dict[str, Any]],
        summary: str
    ) -> None:
        """
        Post a comprehensive review with summary and comments.
        
        Args:
            pr: PullRequest object
            review_comments: List of review comment dictionaries
            summary: Overall review summary
        """
        # Format the complete review
        review_body = f"## 🤖 Automated Code Review\n\n{summary}\n\n"
        
        if review_comments:
            review_body += f"### Found {len(review_comments)} issues:\n\n"
            
            for idx, comment in enumerate(review_comments, 1):
                severity = comment.get("severity", "MEDIUM")
                category = comment.get("category", "General")
                file_path = comment.get("file", "")
                line_num = comment.get("line", "")
                issue = comment.get("issue", "")
                suggestion = comment.get("suggestion", "")
                
                emoji = {
                    "CRITICAL": "🔴",
                    "HIGH": "🟠",
                    "MEDIUM": "🟡",
                    "LOW": "🟢"
                }.get(severity, "⚪")
                
                review_body += f"{idx}. {emoji} **{severity} - {category}**\n"
                if file_path:
                    review_body += f"   - File: `{file_path}`"
                    if line_num:
                        review_body += f" (Line {line_num})"
                    review_body += "\n"
                review_body += f"   - Issue: {issue}\n"
                if suggestion:
                    review_body += f"   - Suggestion: {suggestion}\n"
                review_body += "\n"
        else:
            review_body += "### ✅ No issues found! Code looks good.\n\n"
        
        review_body += "\n---\n*Generated by PR Review Agent*"
        
        # Post the review
        self.post_review_comment(pr, review_body)
        logger.info(f"Posted review summary with {len(review_comments)} comments")
