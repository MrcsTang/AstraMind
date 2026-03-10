from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path


class HistoryStore:
    def __init__(self, base_dir: str | None = None) -> None:
        self.base_dir = Path(base_dir or ".astramind/history")
        self.files_dir = self.base_dir / "files"
        self.index_path = self.base_dir / "index.json"
        self.files_dir.mkdir(parents=True, exist_ok=True)
        self._index = self._load_index()

    def _load_index(self) -> dict:
        if not self.index_path.exists():
            return {"items": []}
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("items"), list):
                return data
        except Exception:
            pass
        return {"items": []}

    def _save_index(self) -> None:
        self.index_path.write_text(json.dumps(self._index, ensure_ascii=False, indent=2), encoding="utf-8")

    def list_items(self) -> list[dict]:
        items = self._index.get("items", [])
        if not isinstance(items, list):
            return []
        return sorted(items, key=lambda x: x.get("created_at", ""), reverse=True)

    def archive_markdown(self, markdown_path: str, title: str | None = None) -> dict | None:
        src = Path(markdown_path)
        if not src.exists() or not src.is_file():
            return None

        content = src.read_text(encoding="utf-8", errors="ignore")
        if not content.strip():
            return None

        item_id = f"h_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
        dst = self.files_dir / f"{item_id}.md"
        shutil.copy2(src, dst)

        first_line = ""
        for line in content.splitlines():
            text = line.strip()
            if text:
                first_line = text
                break

        item = {
            "id": item_id,
            "title": (title or first_line or "Untitled Research Plan")[:120],
            "path": str(dst.as_posix()),
            "preview": content[:3000],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        items = self._index.get("items", [])
        items.append(item)
        self._index["items"] = items
        self._save_index()
        return item

    def delete(self, item_id: str) -> bool:
        items = self._index.get("items", [])
        target = None
        kept = []
        for item in items:
            if item.get("id") == item_id:
                target = item
            else:
                kept.append(item)
        if target is None:
            return False

        path = Path(str(target.get("path", "")))
        if path.exists() and path.is_file():
            path.unlink(missing_ok=True)

        self._index["items"] = kept
        self._save_index()
        return True
