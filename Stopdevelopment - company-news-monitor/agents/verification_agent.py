"""VerificationAgent for validating event URLs and content."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Tuple
from urllib.parse import urlparse

import aiohttp
import logging
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


@dataclass
class VerificationResult:
    """Detailed verification result for an event."""

    # Event being verified
    event_title: str
    event_url: str
    event_date: str | None
    claimed_amount_cad: float | None

    # URL checks
    url_accessible: bool = False
    status_code: int = 0
    final_url: str | None = None  # After redirects
    redirected: bool = False

    # Content checks
    content_fetched: bool = False
    content_length: int = 0
    content_text: str | None = None

    company_mentioned: bool = False
    company_mention_count: int = 0

    # Detail matching
    date_found_in_content: bool = False
    date_matches: bool = False
    amount_found_in_content: bool = False
    amount_matches: bool = False

    # Overall
    verified: bool = False
    confidence_score: float = 0.0
    failure_reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            "event_title": self.event_title,
            "event_url": self.event_url,
            "verified": self.verified,
            "confidence_score": self.confidence_score,
            "content_text": self.content_text,  # Include scraped article content
            "checks": {
                "url_accessible": self.url_accessible,
                "status_code": self.status_code,
                "company_mentioned": self.company_mentioned,
                "date_matches": self.date_matches,
                "amount_matches": self.amount_matches,
            },
            "failure_reasons": self.failure_reasons,
        }


@dataclass
class VerificationFeedback:
    """Feedback to provide to Research Agent."""

    iteration: int
    total_events: int
    verified_count: int
    failed_count: int
    success_rate: float

    # Categorized failures
    url_404_events: List[Dict] = field(default_factory=list)
    wrong_company_events: List[Dict] = field(default_factory=list)
    content_mismatch_events: List[Dict] = field(default_factory=list)
    other_failures: List[Dict] = field(default_factory=list)

    # Verified events to keep
    verified_events: List[Dict] = field(default_factory=list)

    # Suggestions for next iteration
    search_suggestions: List[str] = field(default_factory=list)

    def generate_feedback_message(self, company_name: str) -> str:
        """Generate human-readable feedback for Research Agent."""
        if self.success_rate >= 0.8:
            return f"Good job! {self.verified_count}/{self.total_events} events verified ({self.success_rate:.0%}). Continue with similar quality."

        message = f"Only {self.verified_count} out of {self.total_events} events were verified ({self.success_rate:.0%}).\n\n"
        message += "Issues found:\n\n"

        if self.url_404_events:
            message += f"1. FAKE/BROKEN URLs ({len(self.url_404_events)} events):\n"
            for event in self.url_404_events[:3]:  # Show max 3 examples
                message += f"   - {event['url']} → {event['reason']}\n"
            message += "\n"

        if self.wrong_company_events:
            message += f"2. WRONG COMPANY ({len(self.wrong_company_events)} events):\n"
            for event in self.wrong_company_events[:3]:
                message += f"   - {event['url']} → {event['reason']}\n"
            message += "\n"

        if self.content_mismatch_events:
            message += f"3. CONTENT MISMATCH ({len(self.content_mismatch_events)} events):\n"
            for event in self.content_mismatch_events[:3]:
                message += f"   - {event['title']}: {event['reason']}\n"
            message += "\n"

        message += "INSTRUCTIONS FOR NEXT ATTEMPT:\n"
        message += f"- Be more careful with URLs - {len(self.url_404_events)} fake URLs found\n"
        message += f"- Verify you're researching the right '{company_name}' (not a different company with same name)\n"
        message += "- Extract exact details from articles (don't approximate or round)\n"
        message += "- Focus on authoritative sources (company blog, major tech news sites)\n"

        if self.search_suggestions:
            message += "\nSuggested searches:\n"
            for suggestion in self.search_suggestions:
                message += f"- {suggestion}\n"

        return message


class VerificationAgent:
    """Agent for verifying event URLs and content."""

    def __init__(self, timeout: int = 10, max_content_length: int = 100000):
        """Initialize VerificationAgent.

        Args:
            timeout: HTTP request timeout in seconds
            max_content_length: Maximum content length to fetch
        """
        self.timeout = timeout
        self.max_content_length = max_content_length
        self.logger = logger

    async def verify_events(
        self,
        company_name: str,
        events: List[Dict],
        iteration: int = 1,
    ) -> VerificationFeedback:
        """Verify a list of events.

        Args:
            company_name: Name of company being researched
            events: List of events from Research Agent
            iteration: Current iteration number

        Returns:
            VerificationFeedback with detailed results
        """
        self.logger.info(f"Verifying {len(events)} events for {company_name} (iteration {iteration})")

        # Verify all events in parallel
        verification_tasks = [
            self._verify_single_event(company_name, event) for event in events
        ]
        results = await asyncio.gather(*verification_tasks, return_exceptions=True)

        # Process results
        verified_events = []
        url_404_events = []
        wrong_company_events = []
        content_mismatch_events = []
        other_failures = []

        for i, result in enumerate(results):
            event = events[i]

            if isinstance(result, Exception):
                self.logger.error(f"Verification failed for {event.get('source_url')}: {result}")
                other_failures.append({
                    "title": event.get("title"),
                    "url": event.get("source_url"),
                    "reason": f"Verification error: {str(result)}",
                })
                continue

            if result.verified:
                verified_events.append({
                    "event": event,
                    "verification": result.to_dict(),
                })
            else:
                # Categorize failure
                if not result.url_accessible:
                    url_404_events.append({
                        "title": event.get("title"),
                        "url": event.get("source_url"),
                        "reason": f"HTTP {result.status_code}" if result.status_code else "Connection failed",
                    })
                elif not result.company_mentioned:
                    wrong_company_events.append({
                        "title": event.get("title"),
                        "url": event.get("source_url"),
                        "reason": f"Company '{company_name}' not found in article content",
                    })
                elif not result.amount_matches or not result.date_matches:
                    mismatches = []
                    if not result.amount_matches and event.get("amount_cad"):
                        mismatches.append(f"amount mismatch (claimed ${event.get('amount_cad'):,.0f})")
                    if not result.date_matches and event.get("event_date"):
                        mismatches.append(f"date mismatch (claimed {event.get('event_date')})")
                    content_mismatch_events.append({
                        "title": event.get("title"),
                        "url": event.get("source_url"),
                        "reason": ", ".join(mismatches),
                    })
                else:
                    other_failures.append({
                        "title": event.get("title"),
                        "url": event.get("source_url"),
                        "reason": ", ".join(result.failure_reasons),
                    })

        # Generate search suggestions based on failures
        search_suggestions = self._generate_search_suggestions(
            company_name, url_404_events, wrong_company_events
        )

        verified_count = len(verified_events)
        failed_count = len(events) - verified_count
        success_rate = verified_count / len(events) if events else 0.0

        feedback = VerificationFeedback(
            iteration=iteration,
            total_events=len(events),
            verified_count=verified_count,
            failed_count=failed_count,
            success_rate=success_rate,
            url_404_events=url_404_events,
            wrong_company_events=wrong_company_events,
            content_mismatch_events=content_mismatch_events,
            other_failures=other_failures,
            verified_events=verified_events,
            search_suggestions=search_suggestions,
        )

        self.logger.info(
            f"Verification complete: {verified_count}/{len(events)} events verified ({success_rate:.1%})"
        )

        return feedback

    async def _verify_single_event(
        self, company_name: str, event: Dict
    ) -> VerificationResult:
        """Verify a single event."""
        url = event.get("source_url", "")
        result = VerificationResult(
            event_title=event.get("title", "Unknown"),
            event_url=url,
            event_date=event.get("event_date"),
            claimed_amount_cad=event.get("amount_cad"),
        )

        # Step 1: Check URL is valid format
        if not url or not url.startswith("http"):
            result.failure_reasons.append("Invalid URL format")
            return result

        # Step 2: Fetch URL
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    url,
                    timeout=aiohttp.ClientTimeout(total=self.timeout),
                    allow_redirects=True,
                    headers={
                        "User-Agent": "Mozilla/5.0 (compatible; CompanyNewsBot/1.0)"
                    },
                ) as response:
                    result.status_code = response.status
                    result.final_url = str(response.url)
                    result.redirected = str(response.url) != url

                    if response.status != 200:
                        result.failure_reasons.append(f"HTTP {response.status}")
                        return result

                    result.url_accessible = True

                    # Fetch content
                    content = await response.read()
                    result.content_length = len(content)

                    if result.content_length > self.max_content_length:
                        content = content[: self.max_content_length]

                    result.content_fetched = True

                    # Parse HTML
                    soup = BeautifulSoup(content, "html.parser")

                    # Remove script and style elements
                    for script in soup(["script", "style"]):
                        script.decompose()

                    text = soup.get_text()
                    # Clean up text
                    lines = (line.strip() for line in text.splitlines())
                    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
                    text = " ".join(chunk for chunk in chunks if chunk)

                    result.content_text = text[:10000]  # Store first 10k chars

        except asyncio.TimeoutError:
            result.failure_reasons.append(f"Timeout after {self.timeout}s")
            return result
        except aiohttp.ClientError as e:
            result.failure_reasons.append(f"Connection error: {str(e)}")
            return result
        except Exception as e:
            result.failure_reasons.append(f"Fetch error: {str(e)}")
            return result

        # Step 3: Check company name in content
        result.company_mentioned, result.company_mention_count = self._check_company_in_text(
            company_name, result.content_text
        )

        if not result.company_mentioned:
            result.failure_reasons.append(f"Company '{company_name}' not found in content")

        # Step 4: Check date (if claimed)
        if result.event_date:
            result.date_found_in_content, result.date_matches = self._check_date_in_text(
                result.event_date, result.content_text
            )

        # Step 5: Check amount (if claimed and funding event)
        if result.claimed_amount_cad and event.get("event_type") == "funding":
            result.amount_found_in_content, result.amount_matches = self._check_amount_in_text(
                result.claimed_amount_cad, result.content_text
            )

        # Calculate confidence score and verified status
        result.confidence_score = self._calculate_confidence(result)
        result.verified = result.confidence_score >= 0.7  # 70% threshold

        return result

    def _check_company_in_text(self, company_name: str, text: str) -> Tuple[bool, int]:
        """Check if company name appears in text."""
        if not text:
            return False, 0

        text_lower = text.lower()
        company_lower = company_name.lower()

        # Count exact matches
        count = text_lower.count(company_lower)

        # Also check for variations (e.g., "Cohere AI" when name is "Cohere")
        if count == 0 and " " not in company_lower:
            # Check for name with common suffixes
            for suffix in [" ai", " inc", " corp", " ltd", " technologies"]:
                if text_lower.count(company_lower + suffix) > 0:
                    count = text_lower.count(company_lower + suffix)
                    break

        return count > 0, count

    def _check_date_in_text(self, event_date: str, text: str) -> Tuple[bool, bool]:
        """Check if date appears in text."""
        if not text or not event_date:
            return False, False

        try:
            # Parse event date
            dt = datetime.fromisoformat(event_date.replace("Z", "+00:00"))

            # Look for various date formats in text
            date_patterns = [
                dt.strftime("%Y-%m-%d"),  # 2024-06-04
                dt.strftime("%B %d, %Y"),  # June 04, 2024
                dt.strftime("%b %d, %Y"),  # Jun 04, 2024
                dt.strftime("%d %B %Y"),  # 04 June 2024
                dt.strftime("%m/%d/%Y"),  # 06/04/2024
            ]

            for pattern in date_patterns:
                if pattern.lower() in text.lower():
                    return True, True

            # Date found but doesn't match exactly
            return False, False

        except ValueError:
            return False, False

    def _check_amount_in_text(self, claimed_amount: float, text: str) -> Tuple[bool, bool]:
        """Check if funding amount appears in text."""
        if not text or not claimed_amount:
            return False, False

        # Convert to millions for comparison
        amount_millions = claimed_amount / 1_000_000

        # Look for amount patterns
        # Try various formats: $500M, $500 million, $500,000,000
        patterns = [
            f"${amount_millions:.0f}M",
            f"${amount_millions:.0f} million",
            f"${amount_millions:.1f}M",
            f"${amount_millions:.1f} million",
            f"${claimed_amount:,.0f}",
        ]

        # Also try USD equivalents (approximate conversion from CAD)
        usd_amount = claimed_amount / 1.36  # Rough CAD to USD
        usd_millions = usd_amount / 1_000_000
        patterns.extend([
            f"${usd_millions:.0f}M",
            f"${usd_millions:.0f} million",
        ])

        for pattern in patterns:
            if pattern in text:
                return True, True

        # Check if any large dollar amount is mentioned (might match)
        if re.search(r'\$\d+(?:\.\d+)?[MB]|\$\d{3,}[, ]?\d{0,3}[, ]?\d{0,3}', text):
            return True, False  # Amount found but might not match

        return False, False

    def _calculate_confidence(self, result: VerificationResult) -> float:
        """Calculate overall confidence score."""
        if not result.url_accessible:
            return 0.0

        score = 0.0
        max_score = 0.0

        # URL accessible (required)
        score += 0.3
        max_score += 0.3

        # Company mentioned (required)
        if result.company_mentioned:
            score += 0.4
            # Bonus for multiple mentions
            score += min(result.company_mention_count * 0.02, 0.1)
        max_score += 0.5

        # Date matches (if applicable)
        if result.event_date:
            if result.date_matches:
                score += 0.1
            max_score += 0.1

        # Amount matches (if applicable)
        if result.claimed_amount_cad:
            if result.amount_matches:
                score += 0.1
            max_score += 0.1

        return score / max_score if max_score > 0 else 0.0

    def _generate_search_suggestions(
        self,
        company_name: str,
        url_404_events: List[Dict],
        wrong_company_events: List[Dict],
    ) -> List[str]:
        """Generate search suggestions based on failures."""
        suggestions = []

        if url_404_events:
            suggestions.append(f'Try: site:{company_name.lower().replace(" ", "")}.com press release')
            suggestions.append(f'Try: "{company_name}" site:techcrunch.com')

        if wrong_company_events:
            # Add disambiguating terms
            suggestions.append(f'Try: "{company_name} AI" OR "{company_name} Inc" (to avoid name confusion)')

        if not url_404_events and not wrong_company_events:
            suggestions.append(f'Try: "{company_name}" site:crunchbase.com')

        return suggestions
