"""Orchestrator for multi-agent research workflow."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Dict, List

from .base_agent import (
    AgentResult,
    AnalyzedEvent,
    CompanyResearchRequest,
    ExtractedEvent,
    URLCandidate,
    VerifiedArticle,
)

logger = logging.getLogger(__name__)


class ResearchOrchestrator:
    """Coordinates multiple agents to research companies."""

    def __init__(
        self,
        search_agent,
        verification_agent,
        extraction_agent,
        analysis_agent,
    ):
        """Initialize orchestrator with agents.

        Args:
            search_agent: Agent for finding URLs
            verification_agent: Agent for verifying URLs
            extraction_agent: Agent for extracting events
            analysis_agent: Agent for analyzing events
        """
        self.search_agent = search_agent
        self.verification_agent = verification_agent
        self.extraction_agent = extraction_agent
        self.analysis_agent = analysis_agent
        self.logger = logger

    async def research_company(
        self, request: CompanyResearchRequest
    ) -> AgentResult[List[AnalyzedEvent]]:
        """Research a company using multi-agent workflow.

        Workflow:
        1. SearchAgent finds potential URLs (parallel strategies)
        2. VerificationAgent validates URLs and fetches content
        3. ExtractionAgent extracts structured events
        4. AnalysisAgent scores and analyzes events

        Args:
            request: Company research request

        Returns:
            AgentResult containing list of analyzed events
        """
        self.logger.info(f"Starting research for {request.company_name}")
        start_time = datetime.now()

        try:
            # Step 1: Search for URLs
            self.logger.info(f"[1/4] Searching for URLs for {request.company_name}")
            search_result = await self.search_agent.process(request)

            if not search_result.success:
                return self._failure(
                    f"Search failed: {search_result.error}",
                    stage="search",
                )

            url_candidates: List[URLCandidate] = search_result.data
            self.logger.info(
                f"Found {len(url_candidates)} URL candidates from {search_result.metadata.get('strategies_used', 0)} strategies"
            )

            if not url_candidates:
                self.logger.info(f"No URLs found for {request.company_name}")
                return self._success(
                    [],
                    stage="completed",
                    urls_found=0,
                    duration_seconds=(datetime.now() - start_time).total_seconds(),
                )

            # Step 2: Verify URLs and fetch content
            self.logger.info(
                f"[2/4] Verifying {len(url_candidates)} URLs for {request.company_name}"
            )
            verification_result = await self.verification_agent.process(url_candidates)

            if not verification_result.success:
                return self._failure(
                    f"Verification failed: {verification_result.error}",
                    stage="verification",
                )

            verified_articles: List[VerifiedArticle] = verification_result.data
            valid_articles = [a for a in verified_articles if a.relevant]
            self.logger.info(
                f"Verified {len(valid_articles)}/{len(url_candidates)} URLs as valid and relevant"
            )

            if not valid_articles:
                self.logger.info(f"No valid articles found for {request.company_name}")
                return self._success(
                    [],
                    stage="completed",
                    urls_found=len(url_candidates),
                    urls_verified=0,
                    duration_seconds=(datetime.now() - start_time).total_seconds(),
                )

            # Step 3: Extract events from verified articles
            self.logger.info(
                f"[3/4] Extracting events from {len(valid_articles)} verified articles"
            )
            extraction_tasks = [
                self.extraction_agent.process((request, article))
                for article in valid_articles
            ]
            extraction_results = await asyncio.gather(*extraction_tasks, return_exceptions=True)

            extracted_events: List[ExtractedEvent] = []
            for i, result in enumerate(extraction_results):
                if isinstance(result, Exception):
                    self.logger.warning(
                        f"Extraction failed for article {i}: {result}"
                    )
                    continue
                if result.success and result.data:
                    extracted_events.append(result.data)

            self.logger.info(
                f"Extracted {len(extracted_events)} events from {len(valid_articles)} articles"
            )

            if not extracted_events:
                self.logger.info(f"No events extracted for {request.company_name}")
                return self._success(
                    [],
                    stage="completed",
                    urls_found=len(url_candidates),
                    urls_verified=len(valid_articles),
                    events_extracted=0,
                    duration_seconds=(datetime.now() - start_time).total_seconds(),
                )

            # Step 4: Analyze events
            self.logger.info(f"[4/4] Analyzing {len(extracted_events)} events")
            analysis_tasks = [
                self.analysis_agent.process((request, event))
                for event in extracted_events
            ]
            analysis_results = await asyncio.gather(*analysis_tasks, return_exceptions=True)

            analyzed_events: List[AnalyzedEvent] = []
            for i, result in enumerate(analysis_results):
                if isinstance(result, Exception):
                    self.logger.warning(f"Analysis failed for event {i}: {result}")
                    continue
                if result.success and result.data:
                    analyzed_events.append(result.data)

            duration = (datetime.now() - start_time).total_seconds()
            self.logger.info(
                f"Research completed for {request.company_name}: "
                f"{len(analyzed_events)} events analyzed in {duration:.1f}s"
            )

            return self._success(
                analyzed_events,
                stage="completed",
                urls_found=len(url_candidates),
                urls_verified=len(valid_articles),
                events_extracted=len(extracted_events),
                events_analyzed=len(analyzed_events),
                duration_seconds=duration,
            )

        except Exception as e:
            self.logger.error(f"Orchestration error for {request.company_name}: {e}", exc_info=True)
            return self._failure(
                f"Orchestration error: {str(e)}",
                stage="orchestration",
            )

    def _success(self, data: List[AnalyzedEvent], **metadata) -> AgentResult[List[AnalyzedEvent]]:
        """Create success result."""
        return AgentResult(success=True, data=data, metadata=metadata)

    def _failure(self, error: str, **metadata) -> AgentResult[List[AnalyzedEvent]]:
        """Create failure result."""
        return AgentResult(success=False, error=error, metadata=metadata)


class BatchResearchOrchestrator:
    """Orchestrates research for multiple companies in parallel."""

    def __init__(self, research_orchestrator: ResearchOrchestrator, max_concurrent: int = 3):
        """Initialize batch orchestrator.

        Args:
            research_orchestrator: Single company research orchestrator
            max_concurrent: Maximum concurrent companies to research
        """
        self.orchestrator = research_orchestrator
        self.max_concurrent = max_concurrent
        self.logger = logger

    async def research_companies(
        self, requests: List[CompanyResearchRequest]
    ) -> List[AgentResult[List[AnalyzedEvent]]]:
        """Research multiple companies with concurrency control.

        Args:
            requests: List of company research requests

        Returns:
            List of results, one per company
        """
        self.logger.info(
            f"Starting batch research for {len(requests)} companies "
            f"(max {self.max_concurrent} concurrent)"
        )

        # Create semaphore for concurrency control
        semaphore = asyncio.Semaphore(self.max_concurrent)

        async def research_with_semaphore(request: CompanyResearchRequest):
            async with semaphore:
                return await self.orchestrator.research_company(request)

        # Execute all research tasks with concurrency control
        results = await asyncio.gather(
            *[research_with_semaphore(req) for req in requests],
            return_exceptions=True,
        )

        # Handle exceptions
        final_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                self.logger.error(
                    f"Company {requests[i].company_name} research failed: {result}"
                )
                final_results.append(
                    AgentResult(
                        success=False,
                        error=str(result),
                        metadata={"company_name": requests[i].company_name},
                    )
                )
            else:
                final_results.append(result)

        # Log summary
        successful = sum(1 for r in final_results if r.success)
        total_events = sum(len(r.data) for r in final_results if r.success and r.data)
        self.logger.info(
            f"Batch research completed: {successful}/{len(requests)} companies successful, "
            f"{total_events} total events"
        )

        return final_results
