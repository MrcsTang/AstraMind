from pathlib import Path

from astramind.core.vector_memory import VectorMemory


def test_vector_memory_upsert_and_query(tmp_path: Path) -> None:
    index_path = tmp_path / "memory" / "index.json"
    memory = VectorMemory(index_path=str(index_path))

    memory.upsert(
        doc_id="doc-1",
        doc_type="research_plan",
        text="dynamic graph routing with sparse labels",
        metadata={"tag": "routing"},
    )
    memory.upsert(
        doc_id="doc-2",
        doc_type="research_plan",
        text="diffusion models for image generation",
        metadata={"tag": "vision"},
    )

    results = memory.query("graph routing", top_k=2)
    assert len(results) == 2
    assert results[0]["doc_id"] == "doc-1"
    assert results[0]["score"] >= results[1]["score"]


def test_vector_memory_persistence(tmp_path: Path) -> None:
    index_path = tmp_path / "memory" / "index.json"
    memory_a = VectorMemory(index_path=str(index_path))
    memory_a.upsert(
        doc_id="doc-persist",
        doc_type="research_plan",
        text="traffic graph memory persistence",
        metadata={},
    )

    memory_b = VectorMemory(index_path=str(index_path))
    results = memory_b.query("traffic graph", top_k=1)
    assert len(results) == 1
    assert results[0]["doc_id"] == "doc-persist"
