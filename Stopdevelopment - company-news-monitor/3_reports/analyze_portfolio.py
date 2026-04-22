"""Interactive CLI for portfolio analysis using MongoDB data."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

from bson import ObjectId
from pymongo.collection import Collection
from pymongo.errors import PyMongoError
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from database import operations  # noqa: E402  # pylint: disable=wrong-import-position
from database.schema import get_database  # noqa: E402  # pylint: disable=wrong-import-position

console = Console()


def get_collection(name: str) -> Collection:
    """Return a MongoDB collection handle."""
    try:
        return get_database()[name]
    except PyMongoError as exc:
        raise RuntimeError(f"Failed to access collection '{name}'.") from exc


def fetch_company_by_name(name: str) -> Dict[str, object]:
    """Retrieve a company document, raising when missing."""
    companies = get_collection("companies")
    company = companies.find_one({"name": name})
    if not company:
        raise RuntimeError(f"Company '{name}' not found.")
    return company


def format_currency(value: float | int | None) -> str:
    """Format numeric values for currency display."""
    if not value:
        return "-"
    if value >= 1_000_000:
        return f"${value/1_000_000:,.1f}M"
    if value >= 1_000:
        return f"${value/1_000:,.0f}K"
    return f"${value:,.0f}"


def render_movers(timeframe: int, segment: str, min_momentum: int) -> None:
    if segment != "mid-market":
        console.print(
            "[yellow]Currently only mid-market movers are supported. Showing mid-market results.[/yellow]"
        )

    movers = operations.find_mid_market_movers(days=timeframe, min_momentum=min_momentum)
    if not movers:
        console.print("[red]No movers found for the specified criteria.[/red]")
        return

    table = Table(
        title=f"Mid-Market Movers (last {timeframe} days)",
        box=box.MINIMAL_DOUBLE_HEAD,
        show_lines=False,
    )
    table.add_column("Company", style="bold cyan")
    table.add_column("Momentum", justify="right")
    table.add_column("Trajectory", justify="center")
    table.add_column("Key Events")
    table.add_column("Funding Velocity", justify="right")

    for mover in movers:
        key_events = mover.get("key_events") or []
        formatted_events = "\n".join(
            f"- {event.get('event_type', '').title()}: {event.get('title', '')[:60]}"
            for event in key_events
        ) or "-"
        table.add_row(
            mover.get("company", "-") or "-",
            str(mover.get("momentum_score", "-")),
            mover.get("trajectory", {}).get("classification", "-"),
            formatted_events,
            format_currency(mover.get("funding_velocity")),
        )

    console.print(table)


def render_company_trajectory(company_name: str) -> None:
    company = fetch_company_by_name(company_name)
    trajectory = operations.analyze_company_trajectory(company["_id"], months=18)

    panel_title = Text(company_name, style="bold cyan")
    metadata_table = Table.grid(padding=(0, 1))
    metadata_table.add_column("Field", style="bold")
    metadata_table.add_column("Value")

    metadata_table.add_row("Stage", str(company.get("stage", "-") or "-"))
    metadata_table.add_row(
        "Total Funding", format_currency(operations._to_number(company.get("metadata", {}).get("total_funding_usd")))  # type: ignore[attr-defined]
    )
    metadata_table.add_row(
        "Market Position",
        str(company.get("scores", {}).get("market_position", "-")),
    )

    console.print(Panel(metadata_table, title=panel_title))

    # Funding milestones
    funding_events = trajectory.get("funding_growth", [])
    funding_table = Table(title="Funding Milestones", box=box.MINIMAL)
    funding_table.add_column("Date")
    funding_table.add_column("Amount")
    if funding_events:
        for event in funding_events:
            funding_table.add_row(
                event.get("date").strftime("%Y-%m-%d") if event.get("date") else "-",
                format_currency(event.get("amount")),
            )
    else:
        funding_table.add_row("-", "No funding changes recorded")

    console.print(funding_table)

    # Momentum trends
    momentum_trend = trajectory.get("momentum_trend", [])
    momentum_table = Table(title="Momentum Trend", box=box.MINIMAL)
    momentum_table.add_column("Date")
    momentum_table.add_column("Score", justify="right")
    momentum_table.add_column("Δ", justify="right")

    for point in momentum_trend:
        delta = point.get("delta")
        delta_str = "-" if delta is None else f"{delta:+.1f}"
        momentum_table.add_row(
            point.get("date").strftime("%Y-%m-%d") if point.get("date") else "-",
            str(point.get("score", "-")),
            delta_str,
        )
    console.print(momentum_table)

    classification = trajectory.get("classification", "unknown")
    inflections = trajectory.get("inflection_points", [])
    if inflections:
        bullets = "\n".join(
            f"- {item.get('date').strftime('%Y-%m-%d') if item.get('date') else '-'} "
            f"({item.get('type', '')}, Δ={item.get('magnitude', 0):.1f})"
            for item in inflections
        )
    else:
        bullets = "None detected."

    console.print(
        Panel(
            Text(f"Trajectory classification: {classification}\n{bullets}", justify="left"),
            title="Inflection Points",
        )
    )


def render_large_movers(days: int, threshold: str) -> None:
    movers = operations.find_large_movers(timeframe_days=days, threshold=threshold)
    if not movers:
        console.print("[red]No large movers found for the specified criteria.[/red]")
        return

    table = Table(
        title=f"Breakout Companies (last {days} days)",
        box=box.MINIMAL_DOUBLE_HEAD,
        show_lines=False,
    )
    table.add_column("Company", style="bold cyan")
    table.add_column("Stage")
    table.add_column("Momentum", justify="right")
    table.add_column("Impact", justify="right")
    table.add_column("Movement Score", justify="right")
    table.add_column("Top Events")

    for company in movers:
        scores = company.get("scores") or {}
        events = operations.get_recent_events(company["_id"], days=days)[:3]
        top_events = "\n".join(
            f"- {evt.get('event_type', '').title()} ({evt.get('scores', {}).get('significance_score', '-')}) "
            f"{evt.get('title', '')[:50]}"
            for evt in events
        ) or "-"

        table.add_row(
            company.get("name", "-"),
            company.get("stage", "-"),
            str(scores.get("momentum_score", "-")),
            str(scores.get("impact_score", "-")),
            f"{company.get('movement_score', 0):.2f}",
            top_events,
        )

    console.print(table)


def render_sector_trends(industry: str, months: int) -> None:
    trends = operations.analyze_sector_trends(industry, months=months)

    summary = Table.grid(padding=(0, 2))
    summary.add_column(style="bold")
    summary.add_column()
    summary.add_row("Total Funding", format_currency(trends.get("total_funding")))
    summary.add_row("Avg Round Size", format_currency(trends.get("avg_round_size")))
    summary.add_row("Funding Events", str(trends.get("funding_events", 0)))
    summary.add_row("Partnership Velocity", str(trends.get("partnership_velocity", 0)))
    summary.add_row("Gov Engagement", str(trends.get("government_engagement", 0)))

    console.print(
        Panel(
            summary,
            title=f"Sector Overview: {industry} (last {months} months)",
            box=box.ROUNDED,
        )
    )

    investors_table = Table(title="Top Investors", box=box.MINIMAL)
    investors_table.add_column("Investor")
    investors_table.add_column("Count", justify="right")
    for entry in trends.get("top_investors", []):
        investors_table.add_row(entry.get("investor", "-"), str(entry.get("count", 0)))
    if investors_table.row_count:
        console.print(investors_table)

    themes_table = Table(title="Emerging Themes", box=box.MINIMAL)
    themes_table.add_column("Theme")
    themes_table.add_column("Count", justify="right")
    for entry in trends.get("emerging_themes", []):
        themes_table.add_row(entry.get("theme", "-"), str(entry.get("count", 0)))
    if themes_table.row_count:
        console.print(themes_table)

    hot_table = Table(
        title="Hot Companies",
        box=box.MINIMAL_DOUBLE_HEAD,
        show_lines=False,
    )
    hot_table.add_column("Company", style="bold cyan")
    hot_table.add_column("Momentum", justify="right")
    hot_table.add_column("Recent Events", justify="right")
    for company in trends.get("hot_companies", []):
        hot_table.add_row(
            company.get("name", "-"),
            str(company.get("momentum", "-")),
            str(company.get("recent_event_count", "-")),
        )
    if hot_table.row_count:
        console.print(hot_table)


def render_comparison(companies: Sequence[str], refresh: bool) -> None:
    table = Table(
        title="Company Comparison",
        box=box.MINIMAL_DOUBLE_HEAD,
        show_lines=False,
    )
    table.add_column("Company", style="bold cyan")
    table.add_column("Stage")
    table.add_column("Total Funding")
    table.add_column("Momentum", justify="right")
    table.add_column("Impact", justify="right")
    table.add_column("Market Position")
    table.add_column("Events 90d", justify="right")

    for name in companies:
        company = fetch_company_by_name(name)
        if refresh:
            operations.update_company_scores(company["_id"])
            company = fetch_company_by_name(name)

        metadata = company.get("metadata") or {}
        scores = company.get("scores") or {}
        events_90 = operations.get_event_count(company["_id"], days=90)

        table.add_row(
            company.get("name", "-"),
            company.get("stage", "-"),
            format_currency(operations._to_number(metadata.get("total_funding_usd"))),  # type: ignore[attr-defined]
            str(scores.get("momentum_score", "-")),
            str(scores.get("impact_score", "-")),
            str(scores.get("market_position", "-")),
            str(events_90),
        )

    console.print(table)


def parse_companies(value: str) -> List[str]:
    return [name.strip() for name in value.split(",") if name.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Portfolio analysis CLI.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    movers_parser = subparsers.add_parser("movers", help="Show mid-market companies with high momentum.")
    movers_parser.add_argument("--timeframe", type=int, default=90, help="Lookback window in days.")
    movers_parser.add_argument("--type", type=str, default="mid-market", help="Mover segment (currently only mid-market).")
    movers_parser.add_argument("--min-momentum", type=int, default=70, help="Minimum momentum score.")

    trajectory_parser = subparsers.add_parser("trajectory", help="Show company progress over time.")
    trajectory_parser.add_argument("--company", required=True, help="Company name.")

    large_parser = subparsers.add_parser("large-movers", help="Find breakout companies.")
    large_parser.add_argument("--days", type=int, default=180, help="Lookback window in days.")
    large_parser.add_argument(
        "--threshold",
        type=str,
        default="top_10_percent",
        choices=["top_10_percent", "score_above_100", "top_20"],
        help="Selection strategy.",
    )

    sector_parser = subparsers.add_parser("sector", help="Analyze sector trends.")
    sector_parser.add_argument("--industry", required=True, help="Industry name.")
    sector_parser.add_argument("--months", type=int, default=6, help="Lookback window in months.")

    compare_parser = subparsers.add_parser("compare", help="Compare companies side-by-side.")
    compare_parser.add_argument("--companies", required=True, help="Comma-separated list of companies.")
    compare_parser.add_argument(
        "--refresh",
        action="store_true",
        help="Recalculate scores before displaying results.",
    )

    return parser


def main(argv: Iterable[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "movers":
            render_movers(args.timeframe, args.type, args.min_momentum)
        elif args.command == "trajectory":
            render_company_trajectory(args.company)
        elif args.command == "large-movers":
            render_large_movers(args.days, args.threshold)
        elif args.command == "sector":
            render_sector_trends(args.industry, args.months)
        elif args.command == "compare":
            companies = parse_companies(args.companies)
            if not companies:
                raise RuntimeError("No valid company names provided.")
            render_comparison(companies, args.refresh)
        else:  # pragma: no cover - defensive
            parser.print_help()
    except RuntimeError as exc:
        console.print(f"[red]{exc}[/red]")


if __name__ == "__main__":
    main()
