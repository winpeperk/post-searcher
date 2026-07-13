"""
FastAPI-сервис поиска по vk_posts (Qdrant) + RAG-суммаризация через io.net (io.intelligence).

Эндпоинты:
  POST /search  {"query": "...", "top_k": 10} 
  POST /ask     {"query": "...", "top_k": 5}
"""

import os
from contextlib import asynccontextmanager
from typing import List
from openai import OpenAI
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION_NAME = "vk_posts"
EMBED_MODEL_NAME = "intfloat/multilingual-e5-base"
DEFAULT_TOP_K = 10
ASK_TOP_K = 5

IO_BASE_URL = "https://api.intelligence.io.solutions/api/v1/"
IO_MODEL = "deepseek-ai/DeepSeek-V4-Flash"

state = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["model"] = SentenceTransformer(EMBED_MODEL_NAME)
    state["client"] = QdrantClient(url=QDRANT_URL)
    yield
    state.clear()


app = FastAPI(title="VK Posts Search", lifespan=lifespan)


class SearchHit(BaseModel):
    id: str
    score: float
    post_id: int
    url: str
    date: int
    text: str


class SearchResponse(BaseModel):
    query: str
    results: List[SearchHit]


class SearchRequest(BaseModel):
    query: str
    top_k: int = DEFAULT_TOP_K


class AskRequest(BaseModel):
    query: str
    top_k: int = ASK_TOP_K


class AskResponse(BaseModel):
    query: str
    answer: str
    sources: List[SearchHit]


def do_search(query: str, top_k: int) -> List[SearchHit]:
    model: SentenceTransformer = state["model"]
    client: QdrantClient = state["client"]

    query_vector = model.encode("query: " + query, normalize_embeddings=True).tolist()

    raw = client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        with_payload=True,
        limit=top_k * 3,
    ).points

    seen_posts = {}
    for r in raw:
        post_id = r.payload["post_id"]
        if post_id not in seen_posts or r.score > seen_posts[post_id].score:
            seen_posts[post_id] = r

    deduped = sorted(seen_posts.values(), key=lambda r: r.score, reverse=True)[:top_k]

    return [
        SearchHit(
            id=str(r.id),
            score=r.score,
            post_id=r.payload["post_id"],
            url=r.payload["url"],
            date=r.payload["date"],
            text=r.payload["text"],
        )
        for r in deduped
    ]


@app.post("/search", response_model=SearchResponse)
def search_post(req: SearchRequest):
    if "model" not in state:
        raise HTTPException(status_code=503, detail="Сервис ещё не готов")
    results = do_search(req.query, req.top_k)
    return SearchResponse(query=req.query, results=results)


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    if "model" not in state:
        raise HTTPException(status_code=503, detail="Сервис ещё не готов")

    api_key = os.getenv("IOINTELLIGENCE_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="IOINTELLIGENCE_API_KEY не задан в окружении",
        )

    hits = do_search(req.query, req.top_k)
    if not hits:
        return AskResponse(query=req.query, answer="Ничего не найдено по запросу.", sources=[])

    context = "\n".join(
        f"[Пост {i+1}] {h.url}\n{h.text}" for i, h in enumerate(hits)
    )

    system_prompt = (
        "Отвечай на вопрос пользователя только на основе постов VK паблика, приложенных ниже."
        "Если тема по запросу пользователя не представлена в постах — скажи об этом,"
        "не придумывай ответ. Указывай ссылки на каждый пост, который ты приводишь."
        "В выводе укажи все оставшиеся посты, где тема была слабо предствлена, с ссылкой."
    )
    user_prompt = f"Документы:\n{context}\nВопрос пользователя: {req.query}"

    try:
        client = OpenAI(api_key=api_key, base_url=IO_BASE_URL)
        response = client.chat.completions.create(
            model=IO_MODEL,
            max_completion_tokens=2000,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        answer = response.choices[0].message.content
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка вызова LLM: {e}")

    return AskResponse(query=req.query, answer=answer, sources=hits)


@app.get("/health")
def health():
    return {"status": "ok", "ready": "model" in state}


app.mount("/", StaticFiles(directory="static", html=True), name="static")
