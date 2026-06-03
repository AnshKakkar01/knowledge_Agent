"""
memory/memory_store.py — ChromaDB-backed vector memory for Q&A pairs.
"""

import os
import hashlib
import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from pathlib import Path

CHROMA_PATH = os.getenv("CHROMA_PATH", "./memory/chroma")

_client = None
_collection = None


def _get_collection():
    global _client, _collection
    if _collection is not None:
        return _collection

    Path(CHROMA_PATH).mkdir(parents=True, exist_ok=True)
    _client = chromadb.PersistentClient(path=CHROMA_PATH)
    _collection = _client.get_or_create_collection(
        name="qa_memory",
        embedding_function=DefaultEmbeddingFunction(),
        metadata={"hnsw:space": "cosine"},
    )
    return _collection


def save_memory(question: str, answer: str) -> None:
    """Persist a Q&A pair to the vector store."""
    col = _get_collection()
    doc_id = hashlib.md5(question.encode()).hexdigest()
    doc_text = f"Q: {question}\nA: {answer}"
    col.upsert(
        documents=[doc_text],
        ids=[doc_id],
        metadatas=[{"question": question[:200], "answer": answer[:500]}],
    )


def retrieve_memory(query: str, n_results: int = 3) -> list[dict]:
    """
    Retrieve top-n relevant past Q&A pairs for a given query.
    Returns list of {"question": ..., "answer": ..., "distance": ...}
    """
    col = _get_collection()
    count = col.count()
    if count == 0:
        return []

    n = min(n_results, count)
    results = col.query(
        query_texts=[query],
        n_results=n,
        include=["metadatas", "distances"],
    )

    output = []
    for meta, dist in zip(results["metadatas"][0], results["distances"][0]):
        output.append({
            "question": meta.get("question", ""),
            "answer":   meta.get("answer", ""),
            "distance": round(dist, 4),
        })
    return output


def format_memory_context(memories: list[dict]) -> str:
    """Format retrieved memories for inclusion in LLM prompt."""
    if not memories:
        return ""
    lines = ["[Relevant past conversation context]"]
    for m in memories:
        lines.append(f"  Q: {m['question']}")
        lines.append(f"  A: {m['answer']}\n")
    return "\n".join(lines)
