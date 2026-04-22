"""Base agent class for multi-agent research system."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Generic, List, TypeVar

logger = logging.getLogger(__name__)

# Type variables for input and output
TInput = TypeVar('TInput')
TOutput = TypeVar('TOutput')


@dataclass
class AgentResult(Generic[TOutput]):
    """Result container for agent execution."""

    success: bool
    data: TOutput | None = None
    error: str | None = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        """Validate result state."""
        if self.success and self.data is None:
            raise ValueError("Successful result must have data")
        if not self.success and self.error is None:
            raise ValueError("Failed result must have error message")


class BaseAgent(ABC, Generic[TInput, TOutput]):
    """Base class for all research agents."""

    def __init__(self, name: str, config: Dict[str, Any] | None = None):
        """Initialize agent.

        Args:
            name: Agent name for logging and identification
            config: Optional configuration dictionary
        """
        self.name = name
        self.config = config or {}
        self.logger = logging.getLogger(f"{__name__}.{name}")

    @abstractmethod
    async def process(self, input_data: TInput) -> AgentResult[TOutput]:
        """Process input and return result.

        Args:
            input_data: Input data for processing

        Returns:
            AgentResult containing output data or error
        """
        pass

    def _success(self, data: TOutput, **metadata) -> AgentResult[TOutput]:
        """Create success result."""
        return AgentResult(success=True, data=data, metadata=metadata)

    def _failure(self, error: str, **metadata) -> AgentResult[TOutput]:
        """Create failure result."""
        self.logger.error(f"{self.name} failed: {error}")
        return AgentResult(success=False, error=error, metadata=metadata)

    def log_info(self, message: str, **kwargs):
        """Log info message with agent context."""
        self.logger.info(f"[{self.name}] {message}", extra=kwargs)

    def log_warning(self, message: str, **kwargs):
        """Log warning with agent context."""
        self.logger.warning(f"[{self.name}] {message}", extra=kwargs)

    def log_error(self, message: str, **kwargs):
        """Log error with agent context."""
        self.logger.error(f"[{self.name}] {message}", extra=kwargs)


# Data structures for agent communication

@dataclass
class CompanyResearchRequest:
    """Request for researching a company."""

    company_id: str
    company_name: str
    company_description: str | None = None
    company_website: str | None = None
    industry: str | None = None
    location: str | None = None
    since_date: str | None = None  # ISO format date
    max_results: int = 10


@dataclass
class URLCandidate:
    """A URL candidate from search."""

    url: str
    title: str
    snippet: str | None = None
    source: str | None = None  # Which search strategy found it
    date_published: str | None = None  # If available from search


@dataclass
class VerifiedArticle:
    """A verified article with content."""

    url: str
    title: str
    content: str  # Raw text content
    html: str | None = None
    date_published: str | None = None
    status_code: int = 200
    relevant: bool = True
    relevance_reason: str | None = None


@dataclass
class ExtractedEvent:
    """An extracted event from an article."""

    event_type: str  # funding, partnership, exit, etc.
    title: str
    event_date: str  # ISO format
    source_url: str
    source_name: str
    summary: str
    amount_cad: float | None = None
    details: Dict[str, Any] = field(default_factory=dict)
    confidence: str = "medium"  # low, medium, high
    tags: List[str] = field(default_factory=list)


@dataclass
class AnalyzedEvent:
    """An analyzed event with scores."""

    # Original event data
    event: ExtractedEvent

    # Analysis results
    significance_score: int  # 0-100
    reasoning: str
    market_signal: str  # weak, moderate, strong, exceptional
    onepager_worthy: bool
    relevance_score: int  # 1-10
    calculation_breakdown: str | None = None
