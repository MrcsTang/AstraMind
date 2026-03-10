from __future__ import annotations

import json
import math
import re
from dataclasses import asdict
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import httpx

from astramind.config.settings import get_settings


TOKEN_PATTERN = re.compile(r"[\w\-]{2,}", re.UNICODE)


def _tokenize(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_PATTERN.findall(text)]


def _to_vector(tokens: list[str]) -> dict[str, float]:
    counts = Counter(tokens)
    total = sum(counts.values()) or 1
    return {k: v / total for k, v in counts.items()}


def _cosine(v1: dict[str, float], v2: dict[str, float]) -> float:
    if not v1 or not v2:
        return 0.0
    dot = sum(v1.get(k, 0.0) * v2.get(k, 0.0) for k in v1.keys())
    norm1 = math.sqrt(sum(x * x for x in v1.values()))
    norm2 = math.sqrt(sum(x * x for x in v2.values()))
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return dot / (norm1 * norm2)


@dataclass
class MemoryDoc:
    doc_id: str
    doc_type: str
    text: str
    metadata: dict
    vector: dict[str, float]


@dataclass
class LocalChunk:
    chunk_id: str
    doc_id: str
    text: str
    source_path: str
    mtime: float
    tags: list[str]
    vector: dict[str, float]


class VectorMemory:
    def __init__(self, index_path: str | None = None) -> None:
        settings = get_settings()
        self.index_path = Path(index_path or settings.memory_index_path)
        self.local_index_path = Path(settings.memory_local_index_path)
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.local_index_path.parent.mkdir(parents=True, exist_ok=True)
        self._docs: list[MemoryDoc] = []
        self._local_chunks: list[LocalChunk] = []
        self._load()
        self._load_local()

    def _load(self) -> None:
        if not self.index_path.exists():
            self._docs = []
            return
        data = json.loads(self.index_path.read_text(encoding="utf-8"))
        docs = []
        for item in data.get("docs", []):
            docs.append(
                MemoryDoc(
                    doc_id=item["doc_id"],
                    doc_type=item["doc_type"],
                    text=item["text"],
                    metadata=item.get("metadata", {}),
                    vector=item.get("vector", {}),
                )
            )
        self._docs = docs

    def _save(self) -> None:
        payload = {
            "docs": [
                {
                    "doc_id": doc.doc_id,
                    "doc_type": doc.doc_type,
                    "text": doc.text,
                    "metadata": doc.metadata,
                    "vector": doc.vector,
                }
                for doc in self._docs
            ]
        }
        self.index_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _load_local(self) -> None:
        if not self.local_index_path.exists():
            self._local_chunks = []
            return
        data = json.loads(self.local_index_path.read_text(encoding="utf-8"))
        chunks: list[LocalChunk] = []
        for item in data.get("chunks", []):
            if not isinstance(item, dict):
                continue
            chunks.append(
                LocalChunk(
                    chunk_id=str(item.get("chunk_id") or ""),
                    doc_id=str(item.get("doc_id") or ""),
                    text=str(item.get("text") or ""),
                    source_path=str(item.get("source_path") or ""),
                    mtime=float(item.get("mtime") or 0.0),
                    tags=list(item.get("tags") or []),
                    vector=dict(item.get("vector") or {}),
                )
            )
        self._local_chunks = chunks

    def _save_local(self) -> None:
        payload = {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "chunks": [asdict(chunk) for chunk in self._local_chunks],
        }
        self.local_index_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def upsert(self, doc_id: str, doc_type: str, text: str, metadata: dict | None = None) -> None:
        vector = self._embed(text)
        metadata = metadata or {}
        metadata.setdefault("updated_at", datetime.now(timezone.utc).isoformat())

        replaced = False
        for idx, doc in enumerate(self._docs):
            if doc.doc_id == doc_id:
                self._docs[idx] = MemoryDoc(doc_id=doc_id, doc_type=doc_type, text=text, metadata=metadata, vector=vector)
                replaced = True
                break
        if not replaced:
            self._docs.append(MemoryDoc(doc_id=doc_id, doc_type=doc_type, text=text, metadata=metadata, vector=vector))
        self._save()

    def query(self, text: str, top_k: int = 5, doc_type: str | None = None) -> list[dict]:
        q_vec = self._embed(text)
        scored = []
        for doc in self._docs:
            if doc_type and doc.doc_type != doc_type:
                continue
            score = _cosine(q_vec, doc.vector)
            scored.append((score, doc))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "score": round(score, 6),
                "doc_id": doc.doc_id,
                "doc_type": doc.doc_type,
                "text": doc.text,
                "metadata": doc.metadata,
            }
            for score, doc in scored[:top_k]
        ]

    def _embed(self, text: str) -> dict[str, float]:
        embedding = self._embed_with_openrouter(text)
        if embedding:
            return embedding
        return _to_vector(_tokenize(text))

    def _embed_with_openrouter(self, text: str) -> dict[str, float]:
        settings = get_settings()
        if not settings.openrouter_api_key:
            return {}
        payload = {
            "model": settings.embedding_model,
            "input": text,
        }
        headers = {
            "Authorization": f"Bearer {settings.openrouter_api_key}",
            "Content-Type": "application/json",
        }
        url = f"{settings.openrouter_base_url.rstrip('/')}/embeddings"
        try:
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
            rows = data.get("data") if isinstance(data, dict) else None
            if not isinstance(rows, list) or not rows:
                return {}
            emb = rows[0].get("embedding") if isinstance(rows[0], dict) else None
            if not isinstance(emb, list) or not emb:
                return {}
            values: list[float] = []
            for item in emb:
                try:
                    values.append(float(item))
                except Exception:
                    values.append(0.0)
            norm = math.sqrt(sum(v * v for v in values)) or 1.0
            return {f"d{i}": v / norm for i, v in enumerate(values)}
        except Exception:
            return {}

    @staticmethod
    def _chunk_text(text: str, chunk_size: int = 1200) -> list[str]:
        cleaned = (text or "").strip()
        if not cleaned:
            return []
        paras = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
        chunks: list[str] = []
        current = ""
        for para in paras:
            if len(current) + len(para) + 2 <= chunk_size:
                current = f"{current}\n\n{para}".strip()
            else:
                if current:
                    chunks.append(current)
                current = para
        if current:
            chunks.append(current)
        return chunks

    def index_local_paths(self, paths: list[str]) -> dict:
        allowed = {".md", ".txt", ".pdf", ".json", ".py", ".csv", ".yaml", ".yml", ".toml"}
        scanned = 0
        indexed_chunks = 0
        docs_seen: set[str] = set()
        new_chunks: list[LocalChunk] = []

        for raw in paths:
            root = Path(raw)
            if not root.exists():
                continue
            files = [root] if root.is_file() else list(root.rglob("*"))
            for f in files:
                if not f.is_file() or f.suffix.lower() not in allowed:
                    continue
                scanned += 1
                try:
                    text = f.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue
                doc_id = f"local::{f.as_posix()}"
                docs_seen.add(doc_id)
                mtime = f.stat().st_mtime
                tags = _tokenize(f"{f.name} {f.parent.name}")[:8]
                for idx, chunk_text in enumerate(self._chunk_text(text)):
                    chunk_id = f"{doc_id}::c{idx}"
                    vector = self._embed(chunk_text)
                    new_chunks.append(
                        LocalChunk(
                            chunk_id=chunk_id,
                            doc_id=doc_id,
                            text=chunk_text,
                            source_path=f.as_posix(),
                            mtime=mtime,
                            tags=tags,
                            vector=vector,
                        )
                    )
                    indexed_chunks += 1

        self._local_chunks = new_chunks
        self._save_local()
        return {
            "scanned_files": scanned,
            "indexed_chunks": indexed_chunks,
            "docs": len(docs_seen),
            "index_path": str(self.local_index_path),
        }

    def local_status(self) -> dict:
        docs = len({chunk.doc_id for chunk in self._local_chunks})
        return {
            "docs": docs,
            "chunks": len(self._local_chunks),
            "index_path": str(self.local_index_path),
            "exists": self.local_index_path.exists(),
            "updated_at": datetime.fromtimestamp(self.local_index_path.stat().st_mtime, tz=timezone.utc).isoformat()
            if self.local_index_path.exists()
            else None,
        }

    def query_local(self, text: str, top_k: int = 8, min_score: float = 0.0) -> list[dict]:
        q_vec = self._embed(text)
        scored: list[tuple[float, LocalChunk]] = []
        for chunk in self._local_chunks:
            score = _cosine(q_vec, chunk.vector)
            if score >= min_score:
                scored.append((score, chunk))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "score": round(score, 6),
                "chunk_id": chunk.chunk_id,
                "doc_id": chunk.doc_id,
                "source_path": chunk.source_path,
                "text": chunk.text,
                "tags": chunk.tags,
            }
            for score, chunk in scored[:top_k]
        ]
