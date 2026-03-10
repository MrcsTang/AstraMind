from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from astramind.config.settings import get_settings
from astramind.core.schemas import ResearchPlan


class StateStore:
    def __init__(self, base_dir: Path | None = None) -> None:
        settings = get_settings()
        self.base_dir = base_dir or Path(settings.state_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save_checkpoint(self, plan: ResearchPlan, node_name: str) -> Path:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        path = self.base_dir / f"{stamp}_{node_name}.json"
        path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
        return path

    def latest_checkpoint_name(self) -> str | None:
        """Return the filename of the newest checkpoint, or None."""
        if not self.base_dir.exists():
            return None
        files = sorted(self.base_dir.glob("*.json"))
        return files[-1].name if files else None

    def load_latest(self) -> ResearchPlan:
        files = sorted(self.base_dir.glob("*.json"))
        if not files:
            raise FileNotFoundError("No checkpoint found.")
        latest = files[-1]
        data = json.loads(latest.read_text(encoding="utf-8"))
        return ResearchPlan.model_validate(data)

    def load_from_path(self, checkpoint_path: str) -> ResearchPlan:
        path = Path(checkpoint_path)
        if not path.is_absolute():
            path = self.base_dir / path
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Checkpoint not found: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        return ResearchPlan.model_validate(data)
