from __future__ import annotations

import json
import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path


SUPPORTED_AGENTS = {"a1", "a2", "a3", "a4", "a5", "a6"}


class ProjectContextStore:
    def __init__(self, index_path: str | None = None, workspace_root: Path | None = None) -> None:
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        raw_index = Path(index_path or ".astramind/project_context/index.json")
        if not raw_index.is_absolute():
            raw_index = (self.workspace_root / raw_index).resolve()
        self.index_path = raw_index
        self.uploads_dir = self.index_path.parent / "uploads"
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self._index = self._load_index()

    @staticmethod
    def _safe_name(name: str) -> str:
        base = Path(name).name
        safe = re.sub(r"[^\w\-.\u4e00-\u9fff]+", "_", base).strip("._")
        return safe or "upload.txt"

    def save_uploaded_file(self, filename: str, content: bytes) -> str:
        now = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        safe_name = self._safe_name(filename)
        target = self.uploads_dir / f"{now}_{safe_name}"
        idx = 1
        while target.exists():
            target = self.uploads_dir / f"{now}_{idx}_{safe_name}"
            idx += 1
        target.write_bytes(content)
        return target.relative_to(self.workspace_root).as_posix()

    @staticmethod
    def content_hash(content: bytes) -> str:
        return hashlib.sha256(content).hexdigest()

    def find_duplicate_upload(self, source_name: str, content_hash: str) -> dict | None:
        name = self._safe_name(source_name)
        for item in self.list_items():
            if item.get("source_name") == name and item.get("content_hash") == content_hash:
                return item
        return None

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

    @staticmethod
    def _normalize_agents(agents: list[str] | None) -> list[str]:
        normalized = []
        for item in agents or []:
            token = str(item).strip().lower()
            if token in SUPPORTED_AGENTS and token not in normalized:
                normalized.append(token)
        return normalized

    def _resolve_path(self, value: str) -> Path:
        path = Path(value)
        if not path.is_absolute():
            path = (self.workspace_root / path).resolve()
        else:
            path = path.resolve()
        if not str(path).startswith(str(self.workspace_root)):
            raise ValueError("Path must be inside current workspace")
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Context file not found: {path}")
        return path

    def list_candidates(self, limit: int = 300) -> list[str]:
        allowed_ext = {
            ".md",
            ".txt",
            ".py",
            ".json",
            ".yaml",
            ".yml",
            ".toml",
            ".ini",
            ".cfg",
            ".csv",
            ".ts",
            ".js",
            ".tsx",
            ".jsx",
            ".rst",
        }
        ignored_dirs = {".git", ".astramind", "__pycache__", "node_modules", ".venv", "astramind.egg-info"}

        results: list[str] = []
        for path in self.workspace_root.rglob("*"):
            if len(results) >= limit:
                break
            if not path.is_file():
                continue
            if any(part in ignored_dirs for part in path.parts):
                continue
            if path.suffix.lower() not in allowed_ext:
                continue
            try:
                if path.stat().st_size > 1024 * 1024:
                    continue
            except OSError:
                continue
            results.append(path.relative_to(self.workspace_root).as_posix())
        return sorted(results)

    def list_items(self) -> list[dict]:
        items = self._index.get("items", [])
        if not isinstance(items, list):
            return []
        return sorted(items, key=lambda x: x.get("updated_at", ""), reverse=True)

    def upsert(
        self,
        path: str,
        agents: list[str] | None = None,
        source_name: str | None = None,
        content_hash: str | None = None,
    ) -> dict:
        resolved = self._resolve_path(path)
        rel_path = resolved.relative_to(self.workspace_root).as_posix()
        normalized_agents = self._normalize_agents(agents)
        if not normalized_agents:
            normalized_agents = sorted(list(SUPPORTED_AGENTS))

        text = resolved.read_text(encoding="utf-8", errors="ignore")
        excerpt = text[:2000]
        now = datetime.now(timezone.utc).isoformat()

        item = {
            "path": rel_path,
            "agents": normalized_agents,
            "char_count": len(text),
            "excerpt": excerpt,
            "updated_at": now,
        }
        if source_name:
            item["source_name"] = self._safe_name(source_name)
        if content_hash:
            item["content_hash"] = content_hash

        items = self._index.get("items", [])
        replaced = False
        for idx, existing in enumerate(items):
            if existing.get("path") == rel_path:
                items[idx] = item
                replaced = True
                break
        if not replaced:
            items.append(item)
        self._index["items"] = items
        self._save_index()
        return item

    def delete(self, path: str) -> bool:
        target = path.replace("\\", "/")
        items = self._index.get("items", [])
        new_items = [item for item in items if item.get("path") != target]
        deleted = len(new_items) != len(items)
        if deleted:
            self._index["items"] = new_items
            self._save_index()
        return deleted

    def contexts_for_agent(self, agent: str, max_items: int = 4, max_chars: int = 3200) -> list[dict]:
        token = str(agent).strip().lower()
        if token not in SUPPORTED_AGENTS:
            return []

        out: list[dict] = []
        total_chars = 0
        for item in self.list_items():
            agents = item.get("agents") or []
            if token not in agents:
                continue
            excerpt = str(item.get("excerpt") or "")
            if not excerpt:
                continue

            budget = max_chars - total_chars
            if budget <= 0:
                break
            clipped = excerpt[: min(1200, budget)]
            out.append({
                "path": item.get("path"),
                "content": clipped,
                "updated_at": item.get("updated_at"),
                "char_count": item.get("char_count", 0),
            })
            total_chars += len(clipped)
            if len(out) >= max_items:
                break
        return out
