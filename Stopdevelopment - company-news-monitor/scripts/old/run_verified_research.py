"""Run verified research on all companies from 2020."""

import asyncio
import sys
import os
from datetime import datetime, timedelta

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "2_research"))

from update_company_news import (
    RESEARCHER_SYSTEM_PROMPT,
    ANALYZER_SYSTEM_PROMPT,
    make_openai_request_with_retry,
    validate_event,
    analyze_event,
    save_news_event,
    client as openai_client,
)
from agents.verification_agent import VerificationAgent
from database.operations import (
    get_all_companies,
    update_company_last_researched_date,
    update_company_scores,
)

import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s [%(name)s] %(message)s',
    handlers=[
        logging.FileHandler(f"verified_research_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class ResearchWithVerification:
    """Research system with iterative verification feedback loop."""

    def __init__(
        self,
        max_iterations: int = 3,
        target_success_rate: float = 0.75,
    ):
        self.max_iterations = max_iterations
        self.target_success_rate = target_success_rate
        self.verification_agent = VerificationAgent(timeout=15)
        self.logger = logger

    async def research_company_with_verification(
        self,
        company: dict,
        since_date: datetime,
    ) -> list:
        """Research company with verification feedback loop."""
        company_name = company.get("name", "Unknown")
        self.logger.info(f"\n{'='*80}")
        self.logger.info(f"Starting verified research for {company_name}")
        self.logger.info(f"Date range: {since_date.strftime('%Y-%m-%d')} to now")
        self.logger.info(f"{'='*80}")

        all_verified_events = []
        previous_feedback = None

        for iteration in range(1, self.max_iterations + 1):
            self.logger.info(f"\n{'='*60}")
            self.logger.info(f"ITERATION {iteration}/{self.max_iterations} for {company_name}")
            self.logger.info(f"{'='*60}")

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
                f"Iteration {iteration} results: {feedback.verified_count}/{feedback.total_events} verified "
                f"({feedback.success_rate:.1%})"
            )

            # Step 3: Collect verified events
            for verified_item in feedback.verified_events:
                event = verified_item["event"]
                # Check if not already in our list (deduplicate by URL)
                if not any(e.get("source_url") == event.get("source_url") for e in all_verified_events):
                    all_verified_events.append(event)
                    self.logger.info(f"  ✓ Verified: {event.get('title')[:60]}...")

            # Log failures
            if feedback.url_404_events:
                self.logger.warning(f"  ✗ {len(feedback.url_404_events)} URL 404s")
            if feedback.wrong_company_events:
                self.logger.warning(f"  ✗ {len(feedback.wrong_company_events)} wrong company")
            if feedback.content_mismatch_events:
                self.logger.warning(f"  ✗ {len(feedback.content_mismatch_events)} content mismatch")

            # Step 4: Check if we should continue
            if feedback.success_rate >= self.target_success_rate:
                self.logger.info(
                    f"✓ Target success rate reached ({feedback.success_rate:.1%} >= {self.target_success_rate:.1%})"
                )
                break

            if iteration < self.max_iterations:
                # Show feedback for next iteration
                feedback_msg = feedback.generate_feedback_message(company_name)
                self.logger.info(f"\nFeedback for iteration {iteration + 1}:")
                for line in feedback_msg.split('\n')[:10]:  # Show first 10 lines
                    self.logger.info(f"  {line}")
                previous_feedback = feedback
            else:
                self.logger.info(f"Max iterations ({self.max_iterations}) reached")

        self.logger.info(f"\n{'='*60}")
        self.logger.info(f"Research complete for {company_name}: {len(all_verified_events)} verified events")
        self.logger.info(f"{'='*60}\n")

        return all_verified_events

    async def _research_with_feedback(
        self,
        company: dict,
        since_date: datetime,
        feedback,
        iteration: int,
    ) -> list:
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

            feedback_context += """

INSTRUCTIONS FOR THIS ITERATION:
1. Review the feedback carefully - learn from what failed
2. Try the suggested alternative searches
3. Be more conservative about including events
4. Only include URLs you are CONFIDENT are real
5. Double-check you're researching the RIGHT company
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

RESEARCH WINDOW:
- Find news/events since: {since_date.strftime('%Y-%m-%d')}
- Current date: {datetime.now().strftime('%Y-%m-%d')}

ITERATION: {iteration} of {self.max_iterations}

{feedback_context}

CRITICAL REQUIREMENTS:
1. Use web search to find REAL news with REAL URLs
2. Every event MUST have a working source_url starting with https://
3. DO NOT make up or guess URLs
4. Extract exact details from sources
5. If you cannot find verifiable news, return empty array
"""

        try:
            import json
            response = await asyncio.to_thread(
                make_openai_request_with_retry,
                openai_client.chat.completions.create,
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": RESEARCHER_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.2,
            )

            content = response.choices[0].message.content
            if not content:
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
            self.logger.error(f"Research failed: {e}", exc_info=True)
            return []


async def research_single_company_verified(company: dict, since_date: datetime) -> int:
    """Research a single company with verification."""
    company_name = company.get("name", "Unknown")
    company_id = company.get("_id") or company.get("id")

    # Execute research with verification
    research_system = ResearchWithVerification(
        max_iterations=3,
        target_success_rate=0.75,
    )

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
            # Analyze event
            analysis = await asyncio.to_thread(analyze_event, event, company)
            if analysis:
                save_news_event(company_id, event, analysis)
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

    logger.info(f"✓ Completed {company_name}: {saved_count} verified events saved")
    return saved_count


async def main():
    """Run verified research on all companies."""
    companies = get_all_companies()

    # Since date: 2020-01-01
    since_date = datetime(2020, 1, 1)

    logger.info(f"\n{'#'*80}")
    logger.info(f"VERIFIED RESEARCH RUN")
    logger.info(f"{'#'*80}")
    logger.info(f"Companies: {len(companies)}")
    logger.info(f"Date range: {since_date.strftime('%Y-%m-%d')} to {datetime.now().strftime('%Y-%m-%d')}")
    logger.info(f"Max iterations per company: 3")
    logger.info(f"Target success rate: 75%")
    logger.info(f"{'#'*80}\n")

    total_events = 0
    results = []

    for i, company in enumerate(companies, 1):
        company_name = company.get("name")
        logger.info(f"\n[{i}/{len(companies)}] Processing {company_name}...")

        try:
            events_count = await research_single_company_verified(company, since_date)
            total_events += events_count
            results.append({
                "company": company_name,
                "events": events_count,
                "status": "success"
            })
        except Exception as e:
            logger.error(f"Failed to research {company_name}: {e}", exc_info=True)
            results.append({
                "company": company_name,
                "events": 0,
                "status": "failed",
                "error": str(e)
            })

    # Summary
    logger.info(f"\n{'#'*80}")
    logger.info(f"VERIFIED RESEARCH COMPLETE")
    logger.info(f"{'#'*80}")
    logger.info(f"Total companies: {len(companies)}")
    logger.info(f"Total verified events: {total_events}")
    logger.info(f"Average per company: {total_events / len(companies):.1f}")
    logger.info(f"\nBreakdown:")
    for result in results:
        status_icon = "✓" if result["status"] == "success" else "✗"
        logger.info(f"  {status_icon} {result['company']}: {result['events']} events")
    logger.info(f"{'#'*80}\n")


if __name__ == "__main__":
    asyncio.run(main())
