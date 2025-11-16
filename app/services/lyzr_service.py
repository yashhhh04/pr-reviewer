"""
Lyzr Agent service for code review analysis.
Interacts with Lyzr Agent API to analyze code and generate review comments.
"""
from typing import Dict, List, Any, Optional
import requests
import json

from app.core.config import settings
from app.core.logger import logger


class LyzrAgentService:
    """Service for Lyzr Agent API operations."""
    
    def __init__(self):
        """Initialize Lyzr Agent client with API credentials."""
        self.api_key = settings.lyzr_api_key
        self.user_id = settings.lyzr_user_id
        self.agent_id = settings.lyzr_agent_id
        self.base_url = settings.lyzr_base_url
        
        self.headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key
        }
        
        logger.info(f"Lyzr Agent service initialized for agent: {self.agent_id}")
    
    def analyze_code(
        self,
        pr_metadata: Dict[str, Any],
        pr_diff: str,
        files: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Send PR data to Lyzr Agent for analysis.
        
        Args:
            pr_metadata: Pull request metadata
            pr_diff: Complete PR diff
            files: List of changed files with their information
        
        Returns:
            Analysis results from Lyzr Agent
        """
        # Prepare the analysis prompt
        prompt = self._build_analysis_prompt(pr_metadata, pr_diff, files)
        
        # Send request to Lyzr Agent
        try:
            response = self._send_agent_request(prompt)
            logger.info("Successfully received analysis from Lyzr Agent")
            return response
        except Exception as e:
            logger.error(f"Error during code analysis: {e}")
            raise
    
    def _build_analysis_prompt(
        self,
        pr_metadata: Dict[str, Any],
        pr_diff: str,
        files: List[Dict[str, Any]]
    ) -> str:
        """
        Build a comprehensive prompt for the Lyzr Agent.
        
        Args:
            pr_metadata: Pull request metadata
            pr_diff: Complete PR diff
            files: List of changed files
        
        Returns:
            Formatted prompt string
        """
        file_summary = "\n".join([
            f"- {f['filename']} ({f['status']}): +{f['additions']} -{f['deletions']}"
            for f in files
        ])
        
        prompt = f"""
# Pull Request Code Review Analysis

## PR Information:
- **Title**: {pr_metadata['title']}
- **Author**: {pr_metadata['author']}
- **PR Number**: #{pr_metadata['number']}
- **URL**: {pr_metadata['url']}
- **Base Branch**: {pr_metadata['base_branch']}
- **Head Branch**: {pr_metadata['head_branch']}

## PR Description:
{pr_metadata['description'] or 'No description provided'}

## Summary of Changes:
- **Files Changed**: {pr_metadata['changed_files']}
- **Additions**: +{pr_metadata['additions']}
- **Deletions**: -{pr_metadata['deletions']}

## Changed Files:
{file_summary}

## Complete Diff:
```diff
{pr_diff}
```

---

Please analyze this pull request and provide a comprehensive code review. Focus on:
1. Logic errors and bugs
2. Security vulnerabilities
3. Performance issues
4. Code readability and maintainability
5. Best practices violations
6. Missing tests or documentation

For each issue found, provide:
- File path and line number (if applicable)
- Category (Logic/Security/Performance/Readability/Best Practices)
- Severity (CRITICAL/HIGH/MEDIUM/LOW)
- Clear description of the issue
- Specific suggestion for fixing it
- Code example of the fix (if applicable)

**IMPORTANT**: Format your response as a well-structured Markdown document with the following sections:

# 📊 Pull Request Review Summary

## Overview
[Brief summary of the PR]

## 🎯 Key Findings
- **Total Issues Found**: [number]
- **Critical**: [count]
- **High**: [count]
- **Medium**: [count]
- **Low**: [count]

## 🔍 Detailed Issues

### 🔴 Critical Issues
[List critical issues if any]

### 🟠 High Priority Issues
[List high priority issues]

### 🟡 Medium Priority Issues
[List medium priority issues]

### 🟢 Low Priority Issues
[List low priority issues]

For each issue, use this format:
#### [Category] Issue in `filename:line`
**Severity**: [CRITICAL/HIGH/MEDIUM/LOW]

**Problem**: 
[Description of the issue]

**Suggestion**: 
[How to fix it]

**Example**:
```language
[code example]
```

---

## ✅ Positive Aspects
[What's good about this PR]

## 📝 Overall Assessment
[Final thoughts and recommendations]
"""
        return prompt
    
    def _send_agent_request(self, prompt: str) -> Dict[str, Any]:
        """
        Send request to Lyzr Agent API.
        
        Args:
            prompt: Analysis prompt
        
        Returns:
            Agent response
        """
        endpoint = f"{self.base_url}/chat/"
        
        # Generate unique session ID for this PR review
        import time
        session_id = f"{self.agent_id}-{int(time.time())}"
        
        payload = {
            "user_id": self.user_id,
            "agent_id": self.agent_id,
            "session_id": session_id,
            "message": prompt,
            "system_prompt_variables": {},
            "filter_variables": {},
            "features": [],
            "assets": []
        }
        
        logger.info(f"Sending request to Lyzr Agent: {endpoint}")
        
        try:
            response = requests.post(
                endpoint,
                headers=self.headers,
                json=payload,
                timeout=120  # 2 minutes timeout for analysis
            )
            response.raise_for_status()
            
            result = response.json()
            logger.info(f"Received response from Lyzr Agent: {result.get('status', 'unknown')}")
            
            # Extract the agent's response
            agent_response = self._extract_response(result)
            return agent_response
            
        except requests.exceptions.RequestException as e:
            logger.error(f"HTTP error during agent request: {e}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Error parsing agent response: {e}")
            raise
    
    def _extract_response(self, api_response: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract and parse the agent's response from API response.
        
        Args:
            api_response: Raw API response
        
        Returns:
            Parsed agent response with markdown-formatted summary
        """
        try:
            # Extract response text from Lyzr API structure
            if "agent_response" in api_response:
                response_text = api_response["agent_response"]
            elif "response" in api_response:
                response_text = api_response["response"]
            elif "message" in api_response:
                response_text = api_response["message"]
            else:
                response_text = str(api_response)
            
            # Try to parse as JSON first (old format)
            if isinstance(response_text, str):
                # Check if it's JSON format (backward compatibility)
                if response_text.strip().startswith("{") and "total_issues" in response_text:
                    try:
                        json_start = response_text.find("{")
                        json_end = response_text.rfind("}") + 1
                        json_str = response_text[json_start:json_end]
                        parsed_response = json.loads(json_str)
                        return parsed_response
                    except json.JSONDecodeError:
                        pass
                
                # Otherwise, treat as markdown format
                return {
                    "summary": response_text,
                    "total_issues": self._count_issues_in_markdown(response_text),
                    "issues": [],
                    "positive_feedback": self._extract_positive_feedback(response_text),
                    "markdown_format": True  # Flag to indicate markdown format
                }
            
            return response_text
        
        except Exception as e:
            logger.error(f"Error extracting response: {e}")
            return {
                "summary": "Error processing agent response",
                "total_issues": 0,
                "issues": [],
                "positive_feedback": ""
            }
    
    def _count_issues_in_markdown(self, markdown_text: str) -> int:
        """Count issues mentioned in markdown text."""
        import re
        # Look for patterns like "Total Issues Found: 10"
        match = re.search(r'Total Issues Found[:\s]+(\d+)', markdown_text, re.IGNORECASE)
        if match:
            return int(match.group(1))
        
        # Count severity badges as fallback
        severities = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']
        count = sum(markdown_text.count(f'**Severity**: {sev}') for sev in severities)
        return count
    
    def _extract_positive_feedback(self, markdown_text: str) -> str:
        """Extract positive aspects section from markdown."""
        import re
        # Look for "✅ Positive Aspects" section
        match = re.search(r'##\s*✅\s*Positive Aspects\s*\n(.*?)(?=##|$)', markdown_text, re.DOTALL)
        if match:
            return match.group(1).strip()
        return ""
    
    def parse_review_comments(self, agent_response: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Parse agent response into structured review comments.
        
        Args:
            agent_response: Response from Lyzr Agent
        
        Returns:
            List of structured review comments
        """
        if "issues" in agent_response:
            return agent_response["issues"]
        
        # If issues not in expected format, return empty list
        logger.warning("No issues found in agent response")
        return []
