"""Enhanced research system with verification feedback loop."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List

import openai
from dotenv import load_dotenv

load_dotenv()

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.verification_agent import VerificationAgent, VerificationFeedback
from database.operations import (
    get_all_companies,
    save_article,
    update_company_scores,
    update_company_last_researched_date,
)

logger = logging.getLogger(__name__)

# Import existing prompts from update_company_news.py in same directory
from .update_company_news import (
    RESEARCHER_SYSTEM_PROMPT,
    ANALYZER_SYSTEM_PROMPT,
    make_openai_request_with_retry,
    validate_event,
    client as openai_client,
)


class ResearchWithVerification:
    """Research system with iterative verification feedback loop."""

    def __init__(
        self,
        max_iterations: int = 3,
        target_success_rate: float = 0.8,
    ):
        """Initialize research system.

        Args:
            max_iterations: Maximum refinement iterations
            target_success_rate: Target verification rate to stop iterating
        """
        self.max_iterations = max_iterations
        self.target_success_rate = target_success_rate
        self.verification_agent = VerificationAgent()
        self.logger = logger

    async def research_company_with_verification(
        self,
        company: Dict[str, Any],
        since_date: datetime,
    ) -> List[Dict[str, Any]]:
        """Research company with verification feedback loop.

        Args:
            company: Company dictionary
            since_date: Research events since this date

        Returns:
            List of verified and analyzed events
        """
        company_name = company.get("name", "Unknown")
        self.logger.info(f"Starting verified research for {company_name}")

        all_verified_events = []
        previous_feedback = None

        for iteration in range(1, self.max_iterations + 1):
            self.logger.info(f"=== Iteration {iteration}/{self.max_iterations} for {company_name} ===")

            # Step 1: Research with feedback
            events = await self._research_with_feedback(
                company,
                since_date,
                previous_feedback,
                iteration,
            )

            if not events:
                self.logger.info(f"No events found in iteration {iteration}")
                break

            # Step 2: Verify events
            feedback = await self.verification_agent.verify_events(
                company_name,
                events,
                iteration,
            )

            self.logger.info(
                f"Iteration {iteration}: {feedback.verified_count}/{feedback.total_events} verified "
                f"({feedback.success_rate:.1%})"
            )

            # Step 3: Collect verified events
            for verified_item in feedback.verified_events:
                event = verified_item["event"]
                # Check if not already in our list (deduplicate by URL)
                if not any(e.get("source_url") == event.get("source_url") for e in all_verified_events):
                    all_verified_events.append(event)

            # Step 4: Check if we should continue
            if feedback.success_rate >= self.target_success_rate:
                self.logger.info(
                    f"Target success rate reached ({feedback.success_rate:.1%} >= {self.target_success_rate:.1%})"
                )
                break

            if iteration < self.max_iterations:
                # Prepare feedback for next iteration
                previous_feedback = feedback
            else:
                self.logger.info(f"Max iterations ({self.max_iterations}) reached")

        self.logger.info(
            f"Research complete for {company_name}: {len(all_verified_events)} verified events"
        )

        return all_verified_events

    async def _research_with_feedback(
        self,
        company: Dict[str, Any],
        since_date: datetime,
        feedback: VerificationFeedback | None,
        iteration: int,
    ) -> List[Dict[str, Any]]:
        """Execute research with optional feedback from previous iteration."""
        company_name = company.get("name")

        # Build prompt with feedback context
        feedback_context = ""
        if feedback and iteration > 1:
            feedback_message = feedback.generate_feedback_message(company_name)
            feedback_context = f"""
FEEDBACK FROM PREVIOUS ITERATION:
{feedback_message}

VERIFIED EVENTS FROM PREVIOUS ITERATIONS (don't duplicate these):
"""
            for verified_item in feedback.verified_events:
                event = verified_item["event"]
                feedback_context += f"- {event.get('title')} ({event.get('source_url')})\n"

            feedback_context += f"""

INSTRUCTIONS FOR THIS ITERATION:
1. Review the feedback carefully - learn from what failed
2. Try the suggested alternative searches
3. Be more conservative about including events
4. Only include URLs you are CONFIDENT are real
5. Double-check you're researching the RIGHT {company_name} (not a different company)
6. Focus on finding NEW events not already verified above

If you cannot find reliable NEW information, return empty events array.
"""

        # Prepare user prompt
        user_prompt = f"""Research recent news for: {company_name}

Company Info:
- Name: {company_name}
- Description: {company.get('description', 'N/A')}
- Website: {company.get('website', 'N/A')}
- Industry: {company.get('industry', 'N/A')}
- Stage: {company.get('stage', 'N/A')}

RESEARCH WINDOW:
- Find NEW news/events since: {since_date.strftime('%Y-%m-%d')}
- Current date: {datetime.now().strftime('%Y-%m-%d')}

ITERATION: {iteration} of {self.max_iterations}

{feedback_context}

CRITICAL REQUIREMENTS:
1. Use web search to find REAL news with REAL URLs
2. Every event MUST have a working source_url starting with https://
3. DO NOT make up or guess URLs
4. Extract exact details from sources (don't round or approximate)
5. If you cannot find verifiable news, return empty array
"""

        # Call OpenAI (async wrapper around existing sync function)
        self.logger.info(f"Calling research API for {company_name} (iteration {iteration})")

        try:
            response = await asyncio.to_thread(
                make_openai_request_with_retry,
                openai_client.chat.completions.create,
                model="gpt-4o",  # Use gpt-4o for research
                messages=[
                    {"role": "system", "content": RESEARCHER_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.2,
            )

            content = response.choices[0].message.content
            if not content:
                self.logger.warning(f"Empty response from research API")
                return []

            data = json.loads(content)
            events = data.get("events", []) if isinstance(data, dict) else data

            # Validate events
            validated_events = []
            for event in events:
                is_valid, error_msg = validate_event(event)
                if is_valid:
                    validated_events.append(event)
                else:
                    self.logger.warning(f"Invalid event: {error_msg}")

            self.logger.info(f"Found {len(validated_events)} valid events in iteration {iteration}")
            return validated_events

        except Exception as e:
            self.logger.error(f"Research failed for {company_name}: {e}", exc_info=True)
            return []


async def research_single_company_verified(
    company: Dict[str, Any],
    days_back: int = 1825,
) -> int:
    """Research a single company with verification (async wrapper for existing workflow).

    Args:
        company: Company dictionary
        days_back: Days back to research

    Returns:
        Number of events saved
    """
    company_name = company.get("name", "Unknown")
    company_id = company.get("_id") or company.get("id")

    logger.info(f"Starting verified research for {company_name}")

    # Determine cutoff date
    from database.operations import _utc_now, _normalize_datetime

    since_date = _utc_now() - timedelta(days=days_back)
    last_researched = company.get("last_researched_date")
    if last_researched:
        normalized_last_researched = _normalize_datetime(last_researched)
        if normalized_last_researched:
            since_date = max(since_date, normalized_last_researched)
        logger.info(f"Using last researched date as cutoff: {last_researched}")
    else:
        logger.info(f"No previous research, using {days_back} days back")

    # Execute research with verification
    research_system = ResearchWithVerification()
    verified_events = await research_system.research_company_with_verification(
        company, since_date
    )

    if not verified_events:
        logger.info(f"No verified events found for {company_name}")
        if company_id:
            try:
                update_company_last_researched_date(company_id)
            except Exception as e:
                logger.error(f"Error updating research date: {e}")
        return 0

    # Analyze and save verified events
    saved_count = 0
    for event in verified_events:
        try:
            # Analyze event (reuse existing analysis function)
            analysis = await _analyze_event_async(event, company)
            if analysis:
                _save_news_event_sync(company_id, event, analysis)
                saved_count += 1
        except Exception as e:
            logger.error(f"Error processing event: {e}", exc_info=True)

    # Update company status
    if company_id:
        try:
            update_company_last_researched_date(company_id)
            update_company_scores(company_id)
        except Exception as e:
            logger.error(f"Error updating company: {e}")

    logger.info(f"Completed {company_name}: {saved_count} verified events saved")
    return saved_count


async def _analyze_event_async(event: Dict[str, Any], company: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze event (async wrapper)."""
    from update_company_news import analyze_event

    return await asyncio.to_thread(analyze_event, event, company)


def _save_news_event_sync(company_id: str, event: Dict[str, Any], analysis: Dict[str, Any]) -> None:
    """Save news event (sync function)."""
    from update_company_news import save_news_event

    save_news_event(company_id, event, analysis)


async def update_all_companies_verified(days_back: int = 1825, max_concurrent: int = 3) -> None:
    """Research all companies with verification.

    Args:
        days_back: Days back to research
        max_concurrent: Maximum concurrent companies
    """
    companies = get_all_companies()
    logger.info(f"Starting verified research for {len(companies)} companies")

    semaphore = asyncio.Semaphore(max_concurrent)

    async def research_with_semaphore(company):
        async with semaphore:
            return await research_single_company_verified(company, days_back)

    results = await asyncio.gather(
        *[research_with_semaphore(c) for c in companies],
        return_exceptions=True,
    )

    total_events = 0
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            logger.error(f"Company {companies[i].get('name')} failed: {result}")
        else:
            total_events += result

    logger.info(f"Verified research complete. Total events: {total_events}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Research companies with verification")
    parser.add_argument("--all", action="store_true", help="Research all companies")
    parser.add_argument("--company", type=str, help="Research specific company")
    parser.add_argument("--days", type=int, default=1825, help="Days back to research")

    args = parser.parse_args()

    if args.all:
        asyncio.run(update_all_companies_verified(args.days))
    elif args.company:
        companies = get_all_companies()
        company = next((c for c in companies if c.get("name") == args.company), None)
        if company:
            asyncio.run(research_single_company_verified(company, args.days))
        else:
            logger.error(f"Company '{args.company}' not found")
    else:
        parser.print_help()
