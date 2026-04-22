"""CLI utilities for triggering OpenAI Agent Builder runs."""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from typing import Any, Dict, Iterable, List

import openai
from database.operations import create_run_log, update_run_log

POLL_INTERVAL_SECONDS = 5.0
FINAL_STATES = {"completed", "failed", "cancelled"}

client = openai.OpenAI()


def _timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(message: str) -> None:
    print(f"[{_timestamp()}] {message}")


def _serialise_item(item: Any) -> Dict[str, Any]:
    if hasattr(item, "model_dump"):
        return item.model_dump()
    if isinstance(item, dict):
        return item
    return {"value": str(item)}


def _extract_text_blocks(blocks: Iterable[Any]) -> List[str]:
    texts: List[str] = []
    for block in blocks:
        if isinstance(block, str):
            texts.append(block)
            continue
        if hasattr(block, "model_dump"):
            block = block.model_dump()
        if isinstance(block, dict):
            if block.get("type") in {"output_text", "text"}:
                text_value = block.get("text")
                if isinstance(text_value, str):
                    texts.append(text_value)
            elif "value" in block and isinstance(block["value"], str):
                texts.append(block["value"])
            else:
                nested_content = block.get("content")
                if isinstance(nested_content, list):
                    texts.extend(_extract_text_blocks(nested_content))
        else:
            texts.append(str(block))
    return texts


def _summarise_output(agent_id: str, run_id: str) -> str:
    try:
        output = client.beta.agents.runs.output(agent_id=agent_id, run_id=run_id)
    except Exception as exc:  # pragma: no cover - network call
        log(f"Failed to fetch run output: {exc}")
        return ""

    data = getattr(output, "data", []) or []
    fragments: List[str] = []
    for item in data:
        item_dict = _serialise_item(item)
        content = item_dict.get("content")
        if isinstance(content, list):
            fragments.extend(_extract_text_blocks(content))
        elif isinstance(content, str):
            fragments.append(content)
        else:
            fragments.append(str(item_dict))
    summary = "\n".join(fragment.strip() for fragment in fragments if fragment and fragment.strip())
    return summary.strip()


def list_agents() -> List[Dict[str, Any]]:
    log("Fetching agents from OpenAI Agent Builder...")
    try:
        response = client.beta.agents.list()
    except Exception as exc:  # pragma: no cover - network call
        log(f"Unable to list agents: {exc}")
        return []

    agents = getattr(response, "data", []) or []
    if not agents:
        log("No agents available.")
        return []

    entries: List[Dict[str, Any]] = []
    for agent in agents:
        agent_dict = _serialise_item(agent)
        agent_id = agent_dict.get("id", "<unknown>")
        agent_name = agent_dict.get("name") or agent_dict.get("display_name") or "<unnamed agent>"
        log(f"- {agent_name} ({agent_id})")
        entries.append(agent_dict)
    return entries


def _update_run_log(run_id: str, status: str, summary: str, error: str | None = None) -> None:
    updates: Dict[str, Any] = {
        "status": status,
        "end_date": datetime.utcnow(),
        "summary": summary,
    }
    if error:
        updates["errors"] = [error]
    update_run_log(run_id, updates)


def run_monthly_scan(agent_id: str) -> str:
    if not agent_id:
        raise ValueError("agent_id is required.")

    log("Ensure the Flask server is running (python server.py).")
    run_id = create_run_log()
    log(f"Created run log with ID {run_id}.")

    initial_message = f"Run monthly news scan for all companies. Run ID: {run_id}"

    try:
        run = client.beta.agents.runs.create(
            agent_id=agent_id,
            input=[{"role": "user", "content": initial_message}],
        )
    except Exception as exc:  # pragma: no cover - network call
        log(f"Failed to start agent run: {exc}")
        _update_run_log(run_id, "failed", "", str(exc))
        raise

    log(f"Agent run started with ID {run.id}. Polling for status updates...")

    last_status = ""
    current_run: Any | None = None
    try:
        while True:
            current_run = client.beta.agents.runs.retrieve(
                agent_id=agent_id,
                run_id=run.id,
            )
            status = getattr(current_run, "status", "unknown")
            if status != last_status:
                log(f"Run status: {status}")
                last_status = status
            if status in FINAL_STATES:
                break
            time.sleep(POLL_INTERVAL_SECONDS)
    except Exception as exc:  # pragma: no cover - network call
        log(f"Error while polling run: {exc}")
        _update_run_log(run_id, "failed", "", str(exc))
        raise

    if current_run is None:
        current_run = client.beta.agents.runs.retrieve(agent_id=agent_id, run_id=run.id)

    summary = _summarise_output(agent_id, run.id)
    status = last_status or "unknown"

    final_error = ""
    last_error = getattr(current_run, "last_error", None)
    if isinstance(last_error, dict):
        final_error = last_error.get("message", "")
    elif last_error:
        final_error = str(last_error)

    if final_error:
        log(f"Run reported error: {final_error}")

    summary_text = summary or f"Run finished with status '{status}'."
    _update_run_log(run_id, status, summary_text, final_error or None)

    if status == "completed":
        log("Run completed successfully.")
    else:
        log(f"Run finished with status '{status}'.")

    if summary:
        for line in summary.splitlines():
            log(f"Summary: {line}")
    else:
        log(f"Summary: {summary_text}")

    return summary_text


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Trigger Agent Builder workflows.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan_parser = subparsers.add_parser("scan", help="Run the monthly news scan.")
    scan_parser.add_argument("agent_id", help="Agent Builder ID to invoke.")

    subparsers.add_parser("agents", help="List available agents.")
    return parser


def _cli(argv: List[str]) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "agents":
        list_agents()
        return 0

    if args.command == "scan":
        try:
            run_monthly_scan(args.agent_id)
        except Exception as exc:  # pragma: no cover - network call
            log(f"Scan failed: {exc}")
            return 1
        return 0

    parser.error("Unknown command.")
    return 1


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv[1:]))
