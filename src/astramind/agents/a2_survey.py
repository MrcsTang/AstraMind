from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path

from astramind.agents.base_agent import BaseAgent
from astramind.config.settings import get_settings
from astramind.core.prompt_store import load_prompt, render_prompt
from astramind.core.schemas import EvidenceNode
from astramind.core.schemas import PaperCard, ResearchPlan
from astramind.core.vector_memory import VectorMemory
from astramind.tools import ToolCall, get_mcp_registry


class AstraSurveyAgent(BaseAgent):
    TOP_VENUE_HINTS = [
        "neurips",
        "icml",
        "iclr",
        "cvpr",
        "acl",
        "emnlp",
        "aaai",
        "ijcai",
        "tpami",
        "jmlr",
        "nature",
        "science",
    ]
    CLUSTER_KEYWORDS = {
        "LLM": ["llm", "language model", "instruction", "alignment", "prompt"],
        "Graph": ["graph", "gnn", "gcn", "gat"],
        "Retrieval": ["retrieval", "search", "rag", "ranking"],
        "Vision": ["vision", "image", "cv", "diffusion"],
        "Theory": ["generalization", "convergence", "bound", "theory"],
    }
    DOMAIN_HINTS = {
        "graph": ["gnn", "graph neural network", "graph learning"],
        "retrieval": ["rag", "retrieval-augmented generation", "dense retrieval"],
        "reasoning": ["reasoning", "chain of thought", "tool use"],
        "alignment": ["alignment", "rlhf", "preference optimization"],
        "multimodal": ["multimodal", "vision-language", "vlm"],
    }
    SOURCE_WEIGHTS = {
        "openreview": 1.0,
        "scholar": 0.9,
        "openalex": 0.8,
        "arxiv": 0.75,
    }

    name = "AstraSurvey"
    code = "A2"

    @staticmethod
    def _card_key(title: str | None, url: str | None) -> str:
        if url and url.strip():
            return f"url::{url.strip().lower()}"
        return f"title::{(title or '').strip().lower()}"

    @staticmethod
    def _dedupe_cards(cards: list[PaperCard]) -> list[PaperCard]:
        seen: set[str] = set()
        deduped: list[PaperCard] = []
        for card in cards:
            key = AstraSurveyAgent._card_key(card.title, card.url)
            if key in seen:
                continue
            seen.add(key)
            deduped.append(card)
        return deduped

    @classmethod
    def _is_top_venue(cls, venue: str | None) -> bool:
        if not venue:
            return False
        text = venue.lower()
        return any(hint in text for hint in cls.TOP_VENUE_HINTS)

    @classmethod
    def _topic_cluster(cls, text: str) -> str:
        lower = (text or "").lower()
        for label, words in cls.CLUSTER_KEYWORDS.items():
            if any(word in lower for word in words):
                return label
        return "Other"

    @staticmethod
    def _single_paper_summary(card: PaperCard) -> str:
        parts = [
            card.problem_setting or "",
            card.core_method or "",
            card.main_findings or "",
        ]
        text = " | ".join([p.strip() for p in parts if p and p.strip()])
        return text[:240] if text else "summary unavailable"

    @staticmethod
    def _tokenize(text: str) -> set[str]:
        return {t for t in re.split(r"[^a-z0-9]+", (text or "").lower()) if len(t) >= 3}

    def _extract_feedback_terms(self, plan: ResearchPlan) -> list[str]:
        """从已有计划中提取反馈词，驱动 query rewrite。"""
        seeds: list[str] = []
        seeds.extend(plan.limitations or [])
        seeds.extend(plan.metadata.preferences or [])
        if plan.problem_modeling:
            seeds.append(plan.problem_modeling)

        joined = " ".join(seeds).lower()
        terms: list[str] = []
        for trigger, expansions in self.DOMAIN_HINTS.items():
            if trigger in joined:
                terms.extend(expansions)

        dedup: list[str] = []
        seen: set[str] = set()
        for term in terms:
            key = term.strip().lower()
            if key and key not in seen:
                seen.add(key)
                dedup.append(term.strip())
        return dedup[:4]

    def _rewrite_query(self, base_query: str, feedback_terms: list[str]) -> str:
        """按领域词表与反馈词重写查询，提升召回相关性。"""
        terms = [base_query.strip()] if base_query.strip() else ["machine learning"]
        for item in feedback_terms[:3]:
            if item and item.lower() not in terms[0].lower():
                terms.append(item)
        return " ".join(terms).strip()

    def _build_subtopic_queries(self, idea: str, feedback_terms: list[str], max_count: int = 3) -> list[str]:
        """构建一层子题查询列表（模块B最小闭环）。

        规则：
        1) 主查询：idea 前若干词
        2) 方法子题：方法/模型导向
        3) 实验子题：benchmark/evaluation 导向
        """
        cleaned = " ".join((idea or "").split())
        if not cleaned:
            return ["machine learning"]

        base = " ".join(cleaned.split()[:12])
        rewritten = self._rewrite_query(base, feedback_terms)
        candidates = [
            rewritten,
            f"{rewritten} method model",
            f"{rewritten} benchmark evaluation",
        ]
        deduped: list[str] = []
        seen: set[str] = set()
        for item in candidates:
            key = item.strip().lower()
            if not key or key in seen:
                continue
            seen.add(key)
            deduped.append(item.strip())
        return deduped[: max(1, max_count)]

    @classmethod
    def _source_weight(cls, source: str | None) -> float:
        return cls.SOURCE_WEIGHTS.get((source or "").lower(), 0.6)

    @staticmethod
    def _year_weight(year: int | None) -> float:
        if not isinstance(year, int):
            return 0.65
        now_year = datetime.now(timezone.utc).year
        if year >= now_year - 1:
            return 1.0
        if year >= now_year - 3:
            return 0.85
        if year >= now_year - 6:
            return 0.72
        return 0.58

    def _evidence_quality_score(self, item: dict, idea: str) -> float:
        source = item.get("source")
        year = item.get("year")
        title = str(item.get("title") or "")
        summary = str(item.get("summary") or "")
        query = str(item.get("subtopic_query") or "")

        src = self._source_weight(source)
        yr = self._year_weight(year if isinstance(year, int) else None)

        idea_tokens = self._tokenize(idea)
        text_tokens = self._tokenize(f"{title} {summary} {query}")
        overlap = 0.0
        if idea_tokens:
            overlap = min(1.0, len(idea_tokens & text_tokens) / max(1, len(idea_tokens)))

        summary_bonus = 0.1 if len(summary) >= 80 else 0.0
        return (0.45 * overlap) + (0.3 * src) + (0.2 * yr) + summary_bonus

    def _rank_filter_evidence(self, items: list[dict], idea: str, max_items: int = 24) -> list[dict]:
        scored: list[tuple[float, dict]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            score = self._evidence_quality_score(item, idea)
            enriched = dict(item)
            enriched["quality_score"] = round(score, 4)
            scored.append((score, enriched))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[: max(1, max_items)]]

    @staticmethod
    def _evidence_id(item: dict) -> str:
        title = str(item.get("title") or "")
        url = str(item.get("url") or "")
        year = str(item.get("year") or "")
        digest = hashlib.md5(f"{title}|{url}|{year}".encode("utf-8")).hexdigest()[:10]
        return f"E{digest}"

    def _append_evidence_nodes(self, plan: ResearchPlan, evidence: list[dict]) -> None:
        existing = {node.evidence_id for node in plan.evidence_nodes}
        now = datetime.now(timezone.utc).isoformat()
        for item in evidence:
            ev_id = self._evidence_id(item)
            if ev_id in existing:
                continue
            node = EvidenceNode(
                evidence_id=ev_id,
                source_tool=str(item.get("source") or "unknown"),
                title=str(item.get("title") or "untitled"),
                url=item.get("url"),
                snippet=str(item.get("summary") or "")[:400] or None,
                quality_score=float(item.get("quality_score")) if isinstance(item.get("quality_score"), (int, float)) else None,
                retrieved_at=now,
                subtopic_query=item.get("subtopic_query"),
            )
            plan.evidence_nodes.append(node)
            existing.add(ev_id)

    def _cluster_and_compare(self, cards: list[PaperCard]) -> tuple[list[PaperCard], list[str]]:
        cluster_map: dict[str, list[PaperCard]] = {}
        for card in cards:
            summary = self._single_paper_summary(card)
            cluster = self._topic_cluster(f"{card.title} {summary}")
            card.topic_cluster = cluster
            cluster_map.setdefault(cluster, []).append(card)

        gaps: list[str] = []
        if cluster_map:
            covered = ", ".join(sorted(cluster_map.keys()))
            gaps.append(f"当前相关工作主题覆盖：{covered}。")
        if len(cluster_map) <= 1:
            gaps.append("主题覆盖较单一，建议补充跨方法族或跨数据场景对比工作。")
        if any(len(v) == 1 for v in cluster_map.values()):
            gaps.append("部分主题仅有单篇代表作，结论稳定性不足。")
        return cards, gaps

    def run(self, plan: ResearchPlan) -> ResearchPlan:
        registry = get_mcp_registry()
        settings = get_settings()
        memory = VectorMemory()
        idea = plan.selected_upgraded_idea or plan.idea
        feedback_terms = self._extract_feedback_terms(plan)
        subtopic_queries = self._build_subtopic_queries(idea or "machine learning", feedback_terms=feedback_terms, max_count=3)

        # 模块B：一层子题并行（当前以“并行分支+统一汇总”的结构实现）
        branch_results: dict[str, dict[str, object]] = {}
        merged_tool_results: dict[str, object] = {}
        for idx, query in enumerate(subtopic_queries):
            branch_name = f"branch_{idx + 1}"
            results = {
                "arxiv_search": registry.call_with_policy(
                    "arxiv_search",
                    kwargs={"query": query, "max_results": 6},
                    fallback_calls=[
                        ToolCall(name="arxiv_search", kwargs={"query": "graph neural network", "max_results": 6}),
                    ],
                ),
                "openalex_search": registry.call_with_policy(
                    "openalex_search",
                    kwargs={"query": query, "per_page": 6},
                    fallback_calls=[
                        ToolCall(name="openalex_search", kwargs={"query": "graph neural network", "per_page": 6}),
                    ],
                ),
                "scholar_search": registry.call_with_policy(
                    "scholar_search",
                    kwargs={"query": query, "limit": 6},
                    fallback_calls=[
                        ToolCall(name="scholar_search", kwargs={"query": "graph neural network", "limit": 6}),
                    ],
                ),
                "openreview_search": registry.call_with_policy(
                    "openreview_search",
                    kwargs={"query": query, "limit": 6},
                    fallback_calls=[
                        ToolCall(name="openreview_search", kwargs={"query": "graph neural network", "limit": 6}),
                    ],
                ),
            }
            branch_results[branch_name] = {
                "query": query,
                "results": results,
            }

            for tool_name, tool_result in results.items():
                merged_tool_results[f"{branch_name}:{tool_name}"] = tool_result

        # 为保留旧统计字段，主分支使用第一个子题结果
        primary_branch = branch_results.get("branch_1", {})
        primary_results = primary_branch.get("results", {}) if isinstance(primary_branch, dict) else {}
        arxiv_result = primary_results.get("arxiv_search") if isinstance(primary_results, dict) else None
        openalex_result = primary_results.get("openalex_search") if isinstance(primary_results, dict) else None

        raw_evidence: list[dict] = []

        if settings.local_retrieval_enabled:
            local_hits = memory.query_local(
                idea or "machine learning",
                top_k=max(1, int(settings.local_retrieval_topk or 8)),
                min_score=float(settings.local_retrieval_min_score or 0.0),
            )
            for hit in local_hits:
                raw_evidence.append(
                    {
                        "title": Path(hit.get("source_path") or "local_doc").name if isinstance(hit.get("source_path"), str) else "local_doc",
                        "url": None,
                        "venue": "LocalKnowledgeBase",
                        "year": None,
                        "summary": str(hit.get("text") or "")[:600],
                        "source": "local_memory",
                        "subtopic_query": "local-first",
                        "quality_score": hit.get("score"),
                    }
                )

        for branch in branch_results.values():
            if not isinstance(branch, dict):
                continue
            branch_query = str(branch.get("query") or "")
            one_results = branch.get("results")
            if not isinstance(one_results, dict):
                continue
            for tool_name in ["arxiv_search", "openalex_search", "scholar_search", "openreview_search"]:
                tool_items = registry.list_data(one_results.get(tool_name), limit=6)
                for item in tool_items:
                    enriched = dict(item)
                    source_name = tool_name.replace("_search", "")
                    enriched["source"] = source_name
                    enriched["subtopic_query"] = branch_query
                    raw_evidence.append(enriched)

        evidence = self._rank_filter_evidence(raw_evidence, idea=idea or "", max_items=24)
        self._append_evidence_nodes(plan, evidence)
        evidence_by_key: dict[str, dict] = {}
        for item in evidence:
            key = self._card_key(item.get("title"), item.get("url"))
            if key not in evidence_by_key:
                evidence_by_key[key] = item

        pdf_urls = []
        for item in evidence:
            url = item.get("url")
            if isinstance(url, str) and "arxiv.org/abs/" in url:
                pdf_urls.append(url.replace("/abs/", "/pdf/") + ".pdf")
            elif isinstance(url, str) and url.lower().endswith(".pdf"):
                pdf_urls.append(url)
            if len(pdf_urls) >= 1:
                break

        pdf_excerpt = ""
        if pdf_urls:
            pdf_result = registry.call("pdf_parse", url=pdf_urls[0], max_pages=2)
            if pdf_result.ok and isinstance(pdf_result.data, dict):
                pdf_excerpt = str(pdf_result.data.get("text", ""))[:1200]

        evidence_brief = registry.build_evidence_brief(evidence, limit=14)

        payload = self.ask_json(
            system_prompt=load_prompt("a2_survey_system.md"),
            user_prompt=render_prompt(
                "a2_survey_user.md",
                idea=idea,
                retrieved_evidence={"papers": evidence_brief, "pdf_excerpt": pdf_excerpt},
            ),
        )

        cards = []
        for item in payload.get("related_work", [])[:8]:
            try:
                card = PaperCard.model_validate(item)
                key = self._card_key(card.title, card.url)
                evidence_hit = evidence_by_key.get(key)
                if evidence_hit and not card.source:
                    card.source = evidence_hit.get("source")
                if evidence_hit:
                    review = evidence_hit.get("review_summary") or evidence_hit.get("summary")
                    if isinstance(review, str) and review.strip() and card.source in {"openreview", None}:
                        card.review_evidence = [review.strip()[:240]]
                cards.append(card)
            except Exception:
                continue

        if not cards and evidence:
            for item in evidence[:8]:
                if not isinstance(item, dict):
                    continue
                title = item.get("title")
                if not title:
                    continue
                cards.append(
                    PaperCard(
                        title=title,
                        source=item.get("source"),
                        venue=item.get("venue"),
                        year=item.get("year"),
                        url=item.get("url"),
                        main_findings=item.get("summary"),
                        review_evidence=[item.get("summary", "")[:240]] if item.get("source") == "openreview" else [],
                    )
                )

        cards = self._dedupe_cards(cards)
        top_venue_cards = [card for card in cards if self._is_top_venue(card.venue) or card.source == "openreview"]
        if top_venue_cards:
            cards = top_venue_cards

        cards, cluster_gaps = self._cluster_and_compare(cards)

        if cards:
            plan.related_work = cards

        limitations = payload.get("limitations")
        if isinstance(limitations, list):
            plan.limitations = [str(item).strip() for item in limitations if str(item).strip()]

        if len(plan.limitations) < 2:
            inferred = []
            for card in plan.related_work:
                for item in card.limitations:
                    text = str(item).strip()
                    if text:
                        inferred.append(text)
            if inferred:
                merged = plan.limitations + inferred
                deduped = []
                seen: set[str] = set()
                for item in merged:
                    key = item.lower()
                    if key in seen:
                        continue
                    seen.add(key)
                    deduped.append(item)
                plan.limitations = deduped[:6]

        for gap in cluster_gaps:
            if gap not in plan.limitations:
                plan.limitations.append(gap)
        plan.limitations = plan.limitations[:8]
        plan.log(
            self.name,
            "Related work mapped",
            {
                "papers": len(plan.related_work),
                "evidence_raw": len(raw_evidence),
                "evidence_kept": len(evidence),
                "arxiv_hits": len(arxiv_result.data) if arxiv_result.ok and isinstance(arxiv_result.data, list) else 0,
                "openalex_hits": len(openalex_result.data) if openalex_result.ok and isinstance(openalex_result.data, list) else 0,
                "scholar_hits": len(primary_results.get("scholar_search").data) if isinstance(primary_results, dict) and primary_results.get("scholar_search") and primary_results.get("scholar_search").ok and isinstance(primary_results.get("scholar_search").data, list) else 0,
                "openreview_hits": len(primary_results.get("openreview_search").data) if isinstance(primary_results, dict) and primary_results.get("openreview_search") and primary_results.get("openreview_search").ok and isinstance(primary_results.get("openreview_search").data, list) else 0,
                "tool_status": registry.status_map(merged_tool_results),
                "tool_policy": registry.policy_snapshot(),
                "subtopic_queries": subtopic_queries,
                "feedback_terms": feedback_terms,
            },
        )
        return plan
