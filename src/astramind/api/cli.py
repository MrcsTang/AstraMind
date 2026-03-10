from __future__ import annotations

import argparse
import json

from astramind.api.service import AstraMindService
from astramind.config.settings import get_settings
from astramind.core.schemas import Metadata
from astramind.core.state_store import StateStore
from astramind.llm.model_router import resolve_model
from astramind.llm.openrouter_client import OpenRouterClient


def _parse_metadata(raw: str | None) -> Metadata:
    if not raw:
        return Metadata()
    try:
        data = json.loads(raw)
        return Metadata.model_validate(data)
    except Exception as exc:
        raise ValueError(f"Invalid --metadata JSON: {exc}") from exc


def cmd_ping_llm() -> int:
    try:
        client = OpenRouterClient()
        model = resolve_model("A1")
        text = client.chat_completion(
            model=model,
            system_prompt="You are a concise assistant.",
            user_prompt="Reply with exactly: pong",
            temperature=0,
        )
        print(f"model={model} reply={text.strip()}")
    except Exception as exc:
        print(f"ping-llm failed: {exc}")
        return 1
    return 0


def cmd_new_plan(args: argparse.Namespace) -> int:
    try:
        metadata = _parse_metadata(args.metadata)
        service = AstraMindService()
        result = service.generate_plan(idea=args.idea, metadata=metadata)

        output_path = result.markdown_output_path or str(get_settings().output_path)
        print(f"Plan generated: {output_path}")
    except Exception as exc:
        print(f"new-plan failed: {exc}")
        return 1
    return 0


def cmd_inspect_state(args: argparse.Namespace) -> int:
    try:
        store = StateStore()
        if args.from_checkpoint:
            plan = store.load_from_path(args.from_checkpoint)
        else:
            plan = store.load_latest()

        state = plan.model_dump()
        if args.observer_only:
            observer_logs = [
                item
                for item in state.get("execution_log", [])
                if item.get("node") == "WorkflowObserver"
            ]
            tail = max(1, int(args.tail)) if args.tail else len(observer_logs)
            selected_logs = observer_logs[-tail:]
            if args.summary_json:
                summary_items: list[dict] = []
                for item in selected_logs:
                    message = item.get("message", "")
                    payload = item.get("payload", {}) or {}
                    timestamp = item.get("timestamp", "")
                    node = payload.get("node") or (message.split(":")[-1] if ":" in message else "unknown")
                    status = "ok" if str(message).startswith("node_completed") else "error"
                    duration_ms = payload.get("duration_ms")
                    usage = payload.get("usage", {}) or {}
                    total_tokens = usage.get("total_tokens")
                    if total_tokens is None:
                        estimated_in = usage.get("estimated_input_tokens", 0)
                        estimated_out = usage.get("estimated_output_tokens", 0)
                        total_tokens = (estimated_in or 0) + (estimated_out or 0)

                    summary_items.append(
                        {
                            "timestamp": timestamp,
                            "node": node,
                            "status": status,
                            "duration_ms": duration_ms,
                            "tokens": total_tokens,
                            "error": payload.get("error"),
                            "usage": usage,
                        }
                    )
                print(json.dumps(summary_items, ensure_ascii=False, indent=2))
            elif args.summary:
                lines: list[str] = []
                for item in selected_logs:
                    message = item.get("message", "")
                    payload = item.get("payload", {}) or {}
                    timestamp = item.get("timestamp", "")
                    node = payload.get("node") or (message.split(":")[-1] if ":" in message else "unknown")
                    status = "ok" if str(message).startswith("node_completed") else "error"
                    duration_ms = payload.get("duration_ms", "-")
                    usage = payload.get("usage", {}) or {}
                    total_tokens = usage.get("total_tokens")
                    if total_tokens is None:
                        estimated_in = usage.get("estimated_input_tokens", 0)
                        estimated_out = usage.get("estimated_output_tokens", 0)
                        total_tokens = (estimated_in or 0) + (estimated_out or 0)
                    error_text = payload.get("error")
                    if error_text:
                        lines.append(
                            f"{timestamp} | {node} | {status} | {duration_ms}ms | tokens={total_tokens} | error={error_text}"
                        )
                    else:
                        lines.append(
                            f"{timestamp} | {node} | {status} | {duration_ms}ms | tokens={total_tokens}"
                        )
                print("\n".join(lines))
            else:
                print(json.dumps(selected_logs, ensure_ascii=False, indent=2))
        else:
            print(json.dumps(state, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(f"inspect-state failed: {exc}")
        return 1
    return 0


def cmd_rerun(args: argparse.Namespace) -> int:
    try:
        service = AstraMindService()
        result = service.rerun(section=args.section, from_checkpoint=args.from_checkpoint)
        output_path = result.markdown_output_path or str(get_settings().output_path)
        print(f"Rerun complete: section={args.section} output={output_path}")
    except Exception as exc:
        print(f"rerun failed: {exc}")
        return 1
    return 0


def cmd_search_memory(args: argparse.Namespace) -> int:
    try:
        service = AstraMindService()
        results = service.search_memory(query=args.query, top_k=args.top_k, doc_type=args.doc_type)
        print(json.dumps(results, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(f"search-memory failed: {exc}")
        return 1
    return 0


def cmd_render_markdown(args: argparse.Namespace) -> int:
    try:
        service = AstraMindService()
        result = service.render_schema_markdown(from_checkpoint=args.from_checkpoint)
        print(f"Schema markdown rendered: {result['path']}")
    except Exception as exc:
        print(f"render-markdown failed: {exc}")
        return 1
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="astramind")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ping-llm", help="Ping OpenRouter model")

    new_plan = sub.add_parser("new-plan", help="Generate a research plan end-to-end")
    new_plan.add_argument("--idea", required=True, help="Raw research idea")
    new_plan.add_argument(
        "--metadata",
        required=False,
        help='Optional metadata JSON, e.g. {"timeline":"2 months"}',
    )

    inspect = sub.add_parser("inspect-state", help="Inspect checkpoint state")
    inspect.add_argument(
        "--from-checkpoint",
        required=False,
        help="Checkpoint JSON path (absolute or relative to .astramind/state)",
    )
    inspect.add_argument(
        "--observer-only",
        action="store_true",
        help="Only show WorkflowObserver entries from execution_log",
    )
    inspect.add_argument(
        "--tail",
        required=False,
        type=int,
        default=20,
        help="Number of latest observer entries to show when --observer-only is enabled",
    )
    inspect.add_argument(
        "--summary",
        action="store_true",
        help="Show compact one-line operations view (works with --observer-only)",
    )
    inspect.add_argument(
        "--summary-json",
        action="store_true",
        help="Show structured JSON operations view (works with --observer-only)",
    )

    rerun = sub.add_parser("rerun", help="Rerun part of pipeline from latest checkpoint")
    rerun.add_argument(
        "--section",
        required=True,
        choices=["theory", "solution", "experiment"],
        help="Section to rerun",
    )
    rerun.add_argument(
        "--from-checkpoint",
        required=False,
        help="Checkpoint JSON path (absolute or relative to .astramind/state)",
    )

    search_memory = sub.add_parser("search-memory", help="Search vector memory index")
    search_memory.add_argument("--query", required=True, help="Query text")
    search_memory.add_argument("--top-k", required=False, type=int, default=5, help="Top K results")
    search_memory.add_argument(
        "--doc-type",
        required=False,
        help="Optional document type filter, e.g. research_plan",
    )

    render_markdown = sub.add_parser("render-markdown", help="Render markdown from current state schema")
    render_markdown.add_argument(
        "--from-checkpoint",
        required=False,
        help="Checkpoint JSON path (absolute or relative to .astramind/state)",
    )

    args = parser.parse_args()

    if args.command == "ping-llm":
        raise SystemExit(cmd_ping_llm())
    if args.command == "new-plan":
        raise SystemExit(cmd_new_plan(args))
    if args.command == "inspect-state":
        raise SystemExit(cmd_inspect_state(args))
    if args.command == "rerun":
        raise SystemExit(cmd_rerun(args))
    if args.command == "search-memory":
        raise SystemExit(cmd_search_memory(args))
    if args.command == "render-markdown":
        raise SystemExit(cmd_render_markdown(args))


if __name__ == "__main__":
    main()
