"""FastAPI service: POST /ask -> secure agentic RAG. Run: uvicorn app.api:app --port 8080"""
from __future__ import annotations

from functools import lru_cache

from fastapi import FastAPI, Header
from pydantic import BaseModel, Field

from pathlib import Path

from aicommon import AuditLogger, get_chat_model, get_embeddings, get_settings, load_and_chunk
from aicommon.vectorstore import get_qdrant_store

from .graph import build_graph
from .security import SecureRAG

app = FastAPI(title="Secure Agentic RAG (GCP)")
SAMPLE_DIR = Path(__file__).resolve().parent.parent / "data" / "sample"


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=4000)


class AskResponse(BaseModel):
    answer: str
    sources: list[str]
    blocked: bool
    grounded: bool | None = None
    violations: list[str] = []


@lru_cache
def get_service() -> SecureRAG:
    s = get_settings()
    llm = get_chat_model()
    # With QDRANT_URL=':memory:' (demo deploy, no Qdrant Cloud) load the sample policies at startup.
    docs = None
    if s.qdrant_url == ":memory:":
        docs = load_and_chunk(SAMPLE_DIR, extra_metadata={"collection": s.qdrant_collection})
    store = get_qdrant_store(get_embeddings(), s.qdrant_collection, url=s.qdrant_url,
                             api_key=s.qdrant_api_key, docs=docs)
    return SecureRAG(build_graph(llm, store), llm, AuditLogger(s.audit_log_path))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest, x_user_id: str = Header(default="anonymous")):
    return get_service().ask(req.question, user=x_user_id)
