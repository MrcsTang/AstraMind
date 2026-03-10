from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from astramind.api.service import AstraMindService, WIZARD_STEP_ALLOWED_FIELDS
from astramind.config.settings import get_settings
from astramind.core.schemas import Metadata
from astramind.core.state_store import StateStore


class NewPlanRequest(BaseModel):
    idea: str
    metadata: dict[str, Any] | None = None


class RerunRequest(BaseModel):
    section: str
    from_checkpoint: str | None = None


class SearchMemoryRequest(BaseModel):
    query: str
    top_k: int = Field(default=5, ge=1, le=50)
    doc_type: str | None = None


class ProjectContextItem(BaseModel):
    path: str
    agents: list[str] = Field(default_factory=list)


class ProjectContextUpsertRequest(BaseModel):
    items: list[ProjectContextItem] = Field(default_factory=list)


class InspectStateQuery(BaseModel):
    from_checkpoint: str | None = None
    observer_only: bool = False
    tail: int = Field(default=20, ge=1, le=500)


class WizardInitRequest(BaseModel):
    idea: str
    metadata: dict[str, Any] | None = None


class WizardStepRequest(BaseModel):
    step: int = Field(ge=2, le=7)
    from_checkpoint: str | None = None


class WizardUpdateRequest(BaseModel):
    step: int = Field(ge=2, le=7)
    patch: dict[str, Any] = Field(default_factory=dict)
    fields: dict[str, Any] = Field(default_factory=dict)
    from_checkpoint: str | None = None

    @property
    def effective_patch(self) -> dict[str, Any]:
        """Accept either 'patch' or 'fields' from the frontend."""
        return self.patch if self.patch else self.fields


class WizardAcceptRequest(BaseModel):
    step: int = Field(ge=2, le=7)
    from_checkpoint: str | None = None


class WizardInterruptRequest(BaseModel):
    step: int = Field(ge=2, le=7)


class TowerChatRequest(BaseModel):
    message: str
    from_checkpoint: str | None = None
    step: int | None = None


class UtilityRequest(BaseModel):
    from_checkpoint: str | None = None


class EvidenceQuery(BaseModel):
    from_checkpoint: str | None = None


class LocalIndexRebuildRequest(BaseModel):
    force: bool = True


class LocalSearchRequest(BaseModel):
    query: str
    top_k: int = Field(default=8, ge=1, le=50)


app = FastAPI(title="AstraMind Web", version="2.0.0")
service = AstraMindService()
store = StateStore()

static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


def _latest_checkpoint_name() -> str | None:
    return store.latest_checkpoint_name()


def _load_plan_from_optional_checkpoint(from_checkpoint: str | None):
    if from_checkpoint:
        return store.load_from_path(from_checkpoint)
    return store.load_latest()


def _build_wizard_step_fields(plan, step: int) -> dict[str, Any]:
    allowed = WIZARD_STEP_ALLOWED_FIELDS.get(step, set())
    fields: dict[str, Any] = {}
    for key in sorted(list(allowed)):
        value = getattr(plan, key, None)
        # Serialize Pydantic model lists (e.g. solution_candidates)
        if isinstance(value, list) and value and hasattr(value[0], 'model_dump'):
            value = [item.model_dump() for item in value]
        fields[key] = value
    return fields


def _wizard_field_schema(step: int) -> dict[str, dict[str, Any]]:
    schemas: dict[int, dict[str, dict[str, Any]]] = {
        2: {
            "selected_upgraded_idea": {"type": "string", "label": "Selected Upgraded Idea"},
            "phenomena_challenges": {"type": "string", "label": "Phenomena & Challenges"},
            "upgraded_idea_candidates": {"type": "list", "label": "Upgraded Idea Candidates"},
        },
        3: {
            "limitations": {"type": "list", "label": "Limitations"},
            "related_work": {"type": "paper_cards", "label": "Related Work Cards"},
        },
        4: {
            "problem_modeling": {"type": "string", "label": "Problem Modeling"},
            "theoretical_insights": {"type": "string", "label": "Theoretical Insights"},
            "theoretical_contributions": {"type": "list", "label": "Theoretical Contributions"},
        },
        5: {
            "solution_candidates": {"type": "solution_cards", "label": "Solution Candidates"},
            "selected_solution": {"type": "string", "label": "Selected Solution"},
            "methodological_contributions": {"type": "list", "label": "Methodological Contributions"},
            "new_solution": {"type": "string", "label": "New Solution (auto-generated)"},
        },
        6: {
            "new_solution": {"type": "string", "label": "New Solution"},
            "exp_design": {"type": "exp_design", "label": "Experiment Design"},
        },
        7: {
            "markdown_content": {"type": "markdown", "label": "Research Plan Markdown"},
        },
    }
    return schemas.get(step, {})


@app.get("/")
def index() -> FileResponse:
    return FileResponse(static_dir / "index.html")


@app.get("/api/health")
def health() -> dict[str, Any]:
    settings = get_settings()
    return {
        "ok": True,
        "default_model": settings.openrouter_default_model,
        "autogen_enabled": settings.autogen_enabled,
    }


@app.get("/api/wizard/progress")
def wizard_progress() -> dict[str, Any]:
    """Infer wizard progress from checkpoint filenames.

    Scans the state directory for checkpoint JSON files and maps their
    node-name suffixes back to wizard steps so the frontend can restore
    its step/status state after a page refresh.
    """
    if not store.base_dir.exists():
        return {"current_step": None, "step_status": {}, "latest_checkpoint": None}

    import re
    files = sorted(store.base_dir.glob("*.json"))
    if not files:
        return {"current_step": None, "step_status": {}, "latest_checkpoint": None}

    # Map node suffixes to wizard steps
    node_to_step = {"init": 1, "a1": 2, "a2": 3, "a3": 4, "a4": 5, "a5": 6, "a6": 7}
    step_status: dict[int, str] = {}
    current_step = 1

    for f in files:
        name = f.stem  # e.g. "20250101_120000_wizard_accept_s3"
        # Check for wizard_accept_sN
        m = re.search(r"wizard_accept_s(\d+)$", name)
        if m:
            s = int(m.group(1))
            step_status[s] = "accepted"
            current_step = max(current_step, s + 1)
            continue
        # Check for wizard_edit_sN
        m = re.search(r"wizard_edit_s(\d+)$", name)
        if m:
            s = int(m.group(1))
            step_status[s] = "edited"
            current_step = max(current_step, s)
            continue
        # Check for node_error
        m = re.search(r"(.+)_error$", name.split("_", 2)[-1] if name.count("_") >= 2 else "")
        if m:
            node = m.group(1)
            if node in node_to_step:
                s = node_to_step[node]
                step_status[s] = "failed"
                current_step = max(current_step, s)
            continue
        # Check for normal node checkpoint (e.g. "20250101_120000_a1" or "20250101_120000_init")
        parts = name.rsplit("_", 1)
        if len(parts) == 2 or len(parts) == 3:
            node = name.split("_", 2)[-1] if name.count("_") >= 2 else parts[-1]
            if node in node_to_step:
                s = node_to_step[node]
                if node == "init":
                    # init checkpoint 代表用户已输入想法并完成 Step 1，标记为 accepted
                    if step_status.get(s) not in ("accepted", "edited"):
                        step_status[s] = "accepted"
                    # current_step 保持在 1，让用户停留在 Step 1 看到已初始化状态
                    current_step = max(current_step, s)
                else:
                    if step_status.get(s) not in ("accepted", "edited"):
                        step_status[s] = "done"
                    current_step = max(current_step, s)

    # Clamp current_step to 1-7
    current_step = min(current_step, 7)

    return {
        "current_step": current_step,
        "step_status": step_status,
        "latest_checkpoint": files[-1].name if files else None,
    }


@app.post("/api/new-plan")
def new_plan(req: NewPlanRequest) -> dict[str, Any]:
    try:
        metadata = Metadata.model_validate(req.metadata or {})
        result = service.generate_plan(idea=req.idea, metadata=metadata)
        return {
            "ok": True,
            "markdown_output_path": result.markdown_output_path,
            "route_choice": result.route_choice,
            "contributions": result.core_contributions,
            "log_size": len(result.execution_log),
            "latest_checkpoint": _latest_checkpoint_name(),
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/rerun")
def rerun(req: RerunRequest) -> dict[str, Any]:
    try:
        result = service.rerun(section=req.section, from_checkpoint=req.from_checkpoint)
        return {
            "ok": True,
            "section": req.section,
            "markdown_output_path": result.markdown_output_path,
            "route_choice": result.route_choice,
            "log_size": len(result.execution_log),
            "latest_checkpoint": _latest_checkpoint_name(),
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/search-memory")
def search_memory(req: SearchMemoryRequest) -> dict[str, Any]:
    try:
        results = service.search_memory(query=req.query, top_k=req.top_k, doc_type=req.doc_type)
        return {"ok": True, "results": results}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/project-context/candidates")
def project_context_candidates(limit: int = 300) -> dict[str, Any]:
    try:
        items = service.list_project_context_candidates(limit=limit)
        return {"ok": True, "items": items}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/project-context")
def list_project_context() -> dict[str, Any]:
    try:
        return {"ok": True, "items": service.list_project_context_items()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/project-context")
def upsert_project_context(req: ProjectContextUpsertRequest) -> dict[str, Any]:
    try:
        payload = [item.model_dump() for item in req.items]
        items = service.upsert_project_context_items(payload)
        return {"ok": True, "items": items}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/project-context/upload")
async def upload_project_context(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    try:
        payload: list[dict[str, Any]] = []
        for file in files:
            content = await file.read()
            payload.append({"filename": file.filename or "upload.txt", "content": content})
        items = service.upload_and_assign_project_context_files(payload)
        return {"ok": True, "items": items}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.delete("/api/project-context")
def delete_project_context(path: str) -> dict[str, Any]:
    try:
        deleted = service.delete_project_context_item(path)
        return {"ok": True, "deleted": deleted}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/project-context/for-step")
def project_context_for_step(step: int) -> dict[str, Any]:
    if step < 2 or step > 7:
        raise HTTPException(status_code=400, detail="step must be between 2 and 7")
    try:
        return {"ok": True, "items": service.get_project_context_for_step(step)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/evidence/tree")
def evidence_tree(from_checkpoint: str | None = None) -> dict[str, Any]:
    try:
        data = service.get_evidence_tree(from_checkpoint=from_checkpoint)
        return {"ok": True, **data}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/evidence/{evidence_id}")
def evidence_detail(evidence_id: str, from_checkpoint: str | None = None) -> dict[str, Any]:
    try:
        detail = service.get_evidence_detail(evidence_id=evidence_id, from_checkpoint=from_checkpoint)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"evidence not found: {evidence_id}")
        return {"ok": True, "item": detail}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/local-index/rebuild")
def local_index_rebuild(req: LocalIndexRebuildRequest | None = None) -> dict[str, Any]:
    try:
        _ = req.force if req else True
        data = service.rebuild_local_index()
        return {"ok": True, **data}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/local-index/status")
def local_index_status() -> dict[str, Any]:
    try:
        return {"ok": True, **service.get_local_index_status()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/local-search")
def local_search(q: str, top_k: int = 8) -> dict[str, Any]:
    try:
        items = service.local_search(query=q, top_k=top_k)
        return {"ok": True, "items": items}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/obs/runs")
def obs_runs(limit: int = 50) -> dict[str, Any]:
    try:
        items = service.list_obs_runs(limit=limit)
        return {"ok": True, "items": items}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/obs/run/{run_id}")
def obs_run(run_id: str) -> dict[str, Any]:
    try:
        items = service.get_obs_run(run_id=run_id)
        return {"ok": True, "items": items}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/obs/summary")
def obs_summary(window: int = 7) -> dict[str, Any]:
    try:
        return {"ok": True, **service.get_obs_summary(window_days=window)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/history")
def list_history() -> dict[str, Any]:
    try:
        return {"ok": True, "items": service.list_history_items()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.delete("/api/history/{item_id}")
def delete_history(item_id: str) -> dict[str, Any]:
    try:
        deleted = service.delete_history_item(item_id)
        return {"ok": True, "deleted": deleted}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/state")
def inspect_state(
    from_checkpoint: str | None = None,
    observer_only: bool = False,
    tail: int = 20,
) -> dict[str, Any]:
    try:
        args = InspectStateQuery(
            from_checkpoint=from_checkpoint,
            observer_only=observer_only,
            tail=tail,
        )
        if args.from_checkpoint:
            plan = store.load_from_path(args.from_checkpoint)
        else:
            plan = store.load_latest()

        state = plan.model_dump()
        if not args.observer_only:
            return {"ok": True, "state": state}

        observer_logs = [
            item
            for item in state.get("execution_log", [])
            if item.get("node") == "WorkflowObserver"
        ]
        return {"ok": True, "logs": observer_logs[-args.tail :]}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/checkpoints")
def checkpoints(limit: int = 20) -> dict[str, Any]:
    state_dir = store.base_dir
    if not state_dir.exists():
        return {"ok": True, "items": []}

    items = sorted((p.name for p in state_dir.glob("*.json")), reverse=True)
    if limit > 0:
        items = items[:limit]
    return {"ok": True, "items": items}


@app.get("/api/markdown")
def markdown() -> dict[str, Any]:
    """Return the latest generated Markdown content.

    Only serves content if the current plan has a valid
    markdown_output_path – never falls back to the global
    output_path so stale files from a previous session are
    not returned.
    """
    try:
        plan = store.load_latest()
        if not plan.markdown_output_path:
            raise FileNotFoundError(
                "Markdown 尚未生成，请先完成 Step 7"
            )
        output_path = Path(plan.markdown_output_path)
        if not output_path.exists():
            raise FileNotFoundError(
                f"Markdown file not found: {output_path}"
            )
        text = output_path.read_text(encoding="utf-8")
        return {"ok": True, "path": str(output_path), "content": text}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/preview-markdown")
def preview_markdown() -> dict[str, Any]:
    """Render the current plan state to Markdown WITHOUT saving to disk.

    Called after each wizard step is accepted to update the right sidebar.
    Returns rendered content even if Step 7 has not been run yet; fields
    that are not yet populated appear as "待补充" placeholders.
    """
    try:
        plan = store.load_latest()
        from astramind.renderers.research_plan_renderer import render_research_plan
        markdown = render_research_plan(plan)
        return {"ok": True, "content": markdown}
    except FileNotFoundError:
        return {"ok": True, "content": ""}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/wizard/init")
def wizard_init(req: WizardInitRequest) -> dict[str, Any]:
    try:
        metadata = Metadata.model_validate(req.metadata or {})
        result = service.wizard_init(idea=req.idea, metadata=metadata)
        return {
            "ok": True,
            "step": 1,
            "idea": result.idea,
            "metadata": result.metadata.model_dump(),
            "latest_checkpoint": _latest_checkpoint_name(),
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/wizard/init/stream")
async def wizard_init_stream(req: WizardInitRequest) -> StreamingResponse:
    """SSE 流式初始化端点：实时推送初始化进度，支持前端进度可视化。

    推送事件格式：
      data: {"type": "phase", "index": N, "total": M, "message": "..."}
      data: {"type": "result", "ok": true, "latest_checkpoint": "...", ...}
      data: {"type": "error", "detail": "..."}
      data: [DONE]
    """
    # 用于在线程和协程之间传递结果
    result_queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()

    INIT_PHASES = [
        "📋 解析研究想法与元数据…",
        "🗂️ 创建研究计划对象…",
        "💾 保存初始检查点…",
        "🔍 预热本地知识索引（后台）…",
        "✅ 初始化完成，准备进入 Step 2…",
    ]

    async def event_generator():
        # 推送前几个阶段（同步操作，立即完成）
        for i, msg in enumerate(INIT_PHASES[:-1]):
            yield f"data: {json.dumps({'type': 'phase', 'index': i, 'total': len(INIT_PHASES), 'message': msg}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.15)

        # 在线程池中执行实际初始化（避免阻塞事件循环）
        def _do_init():
            try:
                metadata = Metadata.model_validate(req.metadata or {})
                result = service.wizard_init(idea=req.idea, metadata=metadata)
                loop.call_soon_threadsafe(
                    result_queue.put_nowait,
                    {"ok": True, "result": result},
                )
            except Exception as exc:
                loop.call_soon_threadsafe(
                    result_queue.put_nowait,
                    {"ok": False, "error": str(exc)},
                )

        t = threading.Thread(target=_do_init, daemon=True)
        t.start()

        # 等待初始化完成，同时每 0.5s 推送一次心跳保持连接
        while True:
            try:
                item = await asyncio.wait_for(result_queue.get(), timeout=0.5)
                break
            except asyncio.TimeoutError:
                # 推送心跳（空注释行），防止连接超时
                yield ": heartbeat\n\n"

        if not item["ok"]:
            yield f"data: {json.dumps({'type': 'error', 'detail': item['error']}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
            return

        result = item["result"]
        # 推送最后一个阶段
        yield f"data: {json.dumps({'type': 'phase', 'index': len(INIT_PHASES) - 1, 'total': len(INIT_PHASES), 'message': INIT_PHASES[-1]}, ensure_ascii=False)}\n\n"
        await asyncio.sleep(0.1)

        # 推送最终结果
        payload = {
            "type": "result",
            "ok": True,
            "step": 1,
            "idea": result.idea,
            "metadata": result.metadata.model_dump(),
            "latest_checkpoint": _latest_checkpoint_name(),
        }
        yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/wizard/step")
def wizard_step(req: WizardStepRequest) -> dict[str, Any]:
    try:
        result = service.wizard_run_step(step=req.step, from_checkpoint=req.from_checkpoint)
        payload: dict[str, Any] = {
            "ok": True,
            "step": req.step,
            "latest_checkpoint": _latest_checkpoint_name(),
            "route_choice": result.route_choice,
            "contributions": result.core_contributions,
            "related_work_count": len(result.related_work),
            "limitations": result.limitations,
            "has_problem_modeling": bool(result.problem_modeling),
            "has_theoretical_insights": bool(result.theoretical_insights),
            "has_new_solution": bool(result.new_solution),
            "markdown_output_path": result.markdown_output_path,
        }
        if req.step == 2:
            payload["phenomena_challenges"] = result.phenomena_challenges
            payload["selected_upgraded_idea"] = result.selected_upgraded_idea
            payload["upgraded_idea_candidates"] = result.upgraded_idea_candidates
        return payload
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/wizard/fields")
def wizard_fields(step: int, from_checkpoint: str | None = None) -> dict[str, Any]:
    if step < 2 or step > 7:
        raise HTTPException(status_code=400, detail="step must be between 2 and 7")

    try:
        plan = _load_plan_from_optional_checkpoint(from_checkpoint)

        # Step 7 is special: its "field" is the rendered markdown file content.
        if step == 7:
            md_content: str | None = None
            if plan.markdown_output_path:
                try:
                    md_path = Path(plan.markdown_output_path)
                    if md_path.exists():
                        md_content = md_path.read_text(encoding="utf-8")
                except Exception:
                    pass
            return {
                "ok": True,
                "step": step,
                "latest_checkpoint": _latest_checkpoint_name(),
                "fields": {"markdown_content": md_content},
                "schema": _wizard_field_schema(step),
            }

        return {
            "ok": True,
            "step": step,
            "latest_checkpoint": _latest_checkpoint_name(),
            "fields": _build_wizard_step_fields(plan, step),
            "schema": _wizard_field_schema(step),
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/wizard/update")
def wizard_update(req: WizardUpdateRequest) -> dict[str, Any]:
    try:
        result = service.wizard_update_step(
            step=req.step,
            patch=req.effective_patch,
            from_checkpoint=req.from_checkpoint,
        )
        return {
            "ok": True,
            "step": req.step,
            "latest_checkpoint": _latest_checkpoint_name(),
            "route_choice": result.route_choice,
            "contributions": result.core_contributions,
            "related_work_count": len(result.related_work),
            "limitations": result.limitations,
            "has_problem_modeling": bool(result.problem_modeling),
            "has_theoretical_insights": bool(result.theoretical_insights),
            "has_new_solution": bool(result.new_solution),
            "markdown_output_path": result.markdown_output_path,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/wizard/accept")
def wizard_accept(req: WizardAcceptRequest) -> dict[str, Any]:
    try:
        result = service.wizard_accept_step(step=req.step, from_checkpoint=req.from_checkpoint)
        return {
            "ok": True,
            "step": req.step,
            "next_step": min(7, req.step + 1),
            "latest_checkpoint": _latest_checkpoint_name(),
            "route_choice": result.route_choice,
            "markdown_output_path": result.markdown_output_path,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/tower/chat")
def tower_chat(req: TowerChatRequest) -> dict[str, Any]:
    try:
        result = service.tower_chat(message=req.message, from_checkpoint=req.from_checkpoint)
        return {"ok": True, **result}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/render/schema-markdown")
def render_schema_markdown(req: UtilityRequest | None = None) -> dict[str, Any]:
    try:
        checkpoint = req.from_checkpoint if req else None
        result = service.render_schema_markdown(from_checkpoint=checkpoint)
        return {"ok": True, **result}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
#  Step thinking phases (for SSE streaming)
# ---------------------------------------------------------------------------
STEP_PHASES: dict[int, list[str]] = {
    2: [
        "🔍 分析原始 Idea，理解核心研究方向...",
        "🎯 识别关键现象与挑战...",
        "💡 生成升级候选方案...",
        "⏳ AstraCritic 正在生成最终结果...",
    ],
    3: [
        "📚 检索 ArXiv / OpenAlex 等文献源...",
        "📝 构建论文卡片，提取核心方法与发现...",
        "🔎 分析现有研究局限性...",
        "⏳ AstraSurvey 正在整合文献调研结果...",
    ],
    4: [
        "� 分析现象与挑战，识别关键约束...",
        "🔍 检索排行榜 SOTA 定位答案间隙...",
        "🧭 形式化问题框架与目标函数...",
        "💡 推导理论基础与创新点...",
        "⏳ AstraTheorist 正在生成理论分析结果...",
    ],
    5: [
        "🏗️ 基于理论框架构建候选方案...",
        "🛡️ 保守派评估：可行性与验证性分析...",
        "🚀 创新派评估：新颖与范式创新分析...",
        "⚙️ 工程派评估：实现路径与复杂度分析...",
        "📊 合并方法贡献，计算创新度得分...",
        "⏳ AstraArchitect 正在生成候选方案...",
    ],
    6: [
        "🧪 设计实验任务与评估方案...",
        "📦 选择数据集、指标与基线方法...",
        "🔬 规划消融实验与失败模式...",
        "🔗 检索推荐代码仓库...",
        "⏳ AstraForge 正在整合实验设计...",
    ],
    7: [
        "📄 整合所有研究内容...",
        "✍️ 使用 Schema 渲染器格式化文档...",
        "🎨 LLM 润色最终研究计划...",
        "⏳ AstraScribe 正在撰写最终文档...",
    ],
}


def _build_step_payload(step: int, result) -> dict[str, Any]:
    """Build a standard response payload for a wizard step result."""
    payload: dict[str, Any] = {
        "ok": True,
        "step": step,
        "latest_checkpoint": _latest_checkpoint_name(),
        # Deprecated field kept for checkpoint compat
        "route_choice": result.route_choice,
        # New fields
        "selected_solution": result.selected_solution,
        "theoretical_contributions": result.theoretical_contributions,
        "methodological_contributions": result.methodological_contributions,
        "solution_candidates_count": len(result.solution_candidates),
        "contributions": result.core_contributions,
        "related_work_count": len(result.related_work),
        "limitations": result.limitations,
        "has_problem_modeling": bool(result.problem_modeling),
        "has_theoretical_insights": bool(result.theoretical_insights),
        "has_new_solution": bool(result.new_solution),
        "markdown_output_path": result.markdown_output_path,
    }
    if step == 2:
        payload["phenomena_challenges"] = result.phenomena_challenges
        payload["selected_upgraded_idea"] = result.selected_upgraded_idea
        payload["upgraded_idea_candidates"] = result.upgraded_idea_candidates
    if step == 4:
        payload["problem_modeling"] = result.problem_modeling
        payload["theoretical_insights"] = result.theoretical_insights
    if step == 5:
        payload["solution_candidates"] = [c.model_dump() for c in result.solution_candidates]
        payload["selected_solution"] = result.selected_solution
        payload["new_solution"] = result.new_solution
    return payload


@app.post("/api/wizard/interrupt")
def wizard_interrupt(req: WizardInterruptRequest) -> dict[str, Any]:
    """Rollback the current step to before its reasoning started."""
    try:
        result = service.wizard_interrupt_step(step=req.step)
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/wizard/destroy")
def wizard_destroy() -> dict[str, Any]:
    """Delete ALL checkpoints and reset to initial state."""
    try:
        result = service.wizard_destroy()
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/wizard/step/stream")
async def wizard_step_stream(req: WizardStepRequest):
    """SSE streaming endpoint for running a wizard step with thinking phases."""

    async def event_gen():
        phases = STEP_PHASES.get(req.step, ["处理中..."])

        # Send decorative thinking phases (fast, before LLM call)
        for i, phase in enumerate(phases[:-1]):
            event = {
                "type": "phase",
                "index": i,
                "total": len(phases),
                "message": phase,
            }
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.6)

        # Send the final "processing" phase
        proc_event = {
            "type": "phase",
            "index": len(phases) - 1,
            "total": len(phases),
            "message": phases[-1],
        }
        yield f"data: {json.dumps(proc_event, ensure_ascii=False)}\n\n"

        # Run the actual step in a thread pool (blocking LLM call)
        try:
            result = await asyncio.to_thread(
                service.wizard_run_step,
                step=req.step,
                from_checkpoint=req.from_checkpoint,
            )
            payload = _build_step_payload(req.step, result)
            payload["type"] = "result"
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        except Exception as e:
            err = {"type": "error", "detail": str(e)}
            yield f"data: {json.dumps(err, ensure_ascii=False)}\n\n"

        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------------------
#  Download endpoints
# ---------------------------------------------------------------------------

@app.get("/api/download/markdown")
def download_markdown():
    """Download the generated Markdown research plan file."""
    try:
        plan = store.load_latest()
        output_path = Path(plan.markdown_output_path or str(get_settings().output_path))
        if not output_path.exists():
            raise FileNotFoundError(f"Markdown file not found: {output_path}")
        return FileResponse(
            str(output_path),
            media_type="text/markdown",
            filename="research_plan.md",
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/download/pdf")
def download_pdf():
    """Download the research plan as PDF (rendered from Markdown)."""
    try:
        plan = store.load_latest()
        output_path = Path(plan.markdown_output_path or str(get_settings().output_path))
        if not output_path.exists():
            raise FileNotFoundError(f"Markdown file not found: {output_path}")

        md_text = output_path.read_text(encoding="utf-8")

        # Try to use markdown + weasyprint for PDF generation
        try:
            import markdown
            from weasyprint import HTML as WeasyprintHTML

            html_body = markdown.markdown(
                md_text,
                extensions=["tables", "fenced_code", "codehilite", "toc"],
            )
            full_html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"/>
<style>
  body {{ font-family: 'Noto Sans SC', 'Segoe UI', sans-serif; font-size: 12pt; line-height: 1.6; max-width: 800px; margin: 0 auto; padding: 40px; }}
  h1 {{ font-size: 20pt; border-bottom: 2px solid #333; padding-bottom: 8px; }}
  h2 {{ font-size: 16pt; color: #1a5276; margin-top: 24px; }}
  h3 {{ font-size: 13pt; color: #2980b9; }}
  code {{ font-family: monospace; background: #f5f5f5; padding: 2px 4px; border-radius: 3px; }}
  pre {{ background: #f5f5f5; padding: 12px; border-radius: 6px; overflow-x: auto; }}
  blockquote {{ border-left: 3px solid #3498db; padding-left: 12px; color: #555; }}
  table {{ border-collapse: collapse; width: 100%; }} th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
</style>
</head><body>{html_body}</body></html>"""
            pdf_bytes = WeasyprintHTML(string=full_html).write_pdf()
            from fastapi.responses import Response

            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": 'attachment; filename="research_plan.pdf"'},
            )
        except ImportError:
            # Fallback: return markdown as .txt disguised as PDF download
            raise HTTPException(
                status_code=501,
                detail="PDF generation requires 'markdown' and 'weasyprint' packages. "
                       "Install them with: pip install markdown weasyprint. "
                       "For now, please download the Markdown version.",
            )
    except HTTPException:
        raise
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def main() -> None:
    uvicorn.run("astramind.web.app:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
