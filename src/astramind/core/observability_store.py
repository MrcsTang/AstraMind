from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from astramind.config.settings import get_settings
from astramind.core.schemas import RunEvent


class ObservabilityStore:
    def __init__(self, events_path: str | None = None) -> None:
        settings = get_settings()
        self.events_path = Path(events_path or settings.observability_events_path)
        self.events_path.parent.mkdir(parents=True, exist_ok=True)

    def append_event(self, event: RunEvent) -> None:
        line = json.dumps(event.model_dump(), ensure_ascii=False)
        with self.events_path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def _read_events(self) -> list[dict]:
        if not self.events_path.exists():
            return []
        rows: list[dict] = []
        for line in self.events_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            if isinstance(row, dict):
                rows.append(row)
        return rows

    def list_runs(self, limit: int = 50) -> list[dict]:
        groups: dict[str, list[dict]] = defaultdict(list)
        for event in self._read_events():
            run_id = str(event.get("run_id") or "")
            if run_id:
                groups[run_id].append(event)

        items: list[dict] = []
        for run_id, events in groups.items():
            events.sort(key=lambda x: x.get("ts") or "")
            total_latency = sum(int(e.get("latency_ms") or 0) for e in events)
            total_token = sum(int(e.get("token_estimated") or 0) for e in events)
            total_cost = sum(float(e.get("cost_estimated_usd") or 0.0) for e in events)
            items.append(
                {
                    "run_id": run_id,
                    "started_at": events[0].get("ts"),
                    "last_at": events[-1].get("ts"),
                    "event_count": len(events),
                    "total_latency_ms": total_latency,
                    "total_token_estimated": total_token,
                    "total_cost_estimated_usd": round(total_cost, 6),
                }
            )

        items.sort(key=lambda x: str(x.get("last_at") or ""), reverse=True)
        return items[: max(1, limit)]

    def get_run_events(self, run_id: str) -> list[dict]:
        events = [e for e in self._read_events() if str(e.get("run_id") or "") == run_id]
        events.sort(key=lambda x: x.get("ts") or "")
        return events

    def summary(self, window_days: int = 7) -> dict:
        now = datetime.now(timezone.utc)
        runs = self.list_runs(limit=500)
        cutoff = now.timestamp() - (max(1, int(window_days)) * 86400)

        in_window = []
        for run in runs:
            ts = run.get("last_at")
            try:
                dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
            except Exception:
                continue
            if dt.timestamp() >= cutoff:
                in_window.append(run)

        return {
            "window_days": max(1, int(window_days)),
            "runs": len(in_window),
            "avg_latency_ms": int(sum(r["total_latency_ms"] for r in in_window) / len(in_window)) if in_window else 0,
            "total_token_estimated": int(sum(r["total_token_estimated"] for r in in_window)),
            "total_cost_estimated_usd": round(sum(float(r["total_cost_estimated_usd"]) for r in in_window), 6),
        }

