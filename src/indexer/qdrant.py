import json
import uuid
import os
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from sentence_transformers import SentenceTransformer
from tqdm import tqdm


QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION_NAME = "vk_posts"
EMBED_MODEL_NAME = "intfloat/multilingual-e5-base"
VECTOR_SIZE = 768 

INPUT_FILE = "./src/parser/vk_posts.json"
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
UPLOAD_BATCH = 128


def chunk_text(text: str, chunk_size: int, overlap: int, min_chunk_size: int = 200):
    text = text.strip()
    if len(text) <= chunk_size:
        return [text] if text else []

    chunks = []
    start = 0
    n = len(text)

    while start < n:
        end = min(start + chunk_size, n)

        if end < n:
            space_pos = text.rfind(" ", start, end)
            if space_pos > start:
                end = space_pos

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        if end >= n:
            break

        start = end - overlap

    if len(chunks) > 1 and len(chunks[-1]) < min_chunk_size:
        chunks[-2] = chunks[-2] + " " + chunks[-1]
        chunks.pop()

    return chunks


def load_posts(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_points(posts, model: SentenceTransformer):
    chunk_texts = []
    chunk_meta = []

    for post in posts:
        for chunk in chunk_text(post["text"], CHUNK_SIZE, CHUNK_OVERLAP):
            chunk_texts.append(chunk)
            chunk_meta.append(
                {
                    "post_id": post["id"],
                    "url": post["url"],
                    "date": post["date"],
                    "text": chunk,
                }
            )

    print(f"Всего чанков: {len(chunk_texts)}")

    prefixed = ["passage: " + t for t in chunk_texts]
    vectors = model.encode(
        prefixed,
        batch_size=32,
        show_progress_bar=True,
        normalize_embeddings=True,
    )

    points = []
    for vector, meta in zip(vectors, chunk_meta):
        points.append(
            PointStruct(
                id=str(uuid.uuid4()),
                vector=vector.tolist(),
                payload=meta,
            )
        )
    return points


def main():
    posts = load_posts(INPUT_FILE)
    print(f"Постов в файле: {len(posts)}")

    model = SentenceTransformer(EMBED_MODEL_NAME)

    points = build_points(posts, model)

    client = QdrantClient(url=QDRANT_URL)

    client.recreate_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
    )

    for i in tqdm(range(0, len(points), UPLOAD_BATCH)):
        batch = points[i : i + UPLOAD_BATCH]
        client.upsert(collection_name=COLLECTION_NAME, points=batch, wait=True)

    count = client.count(collection_name=COLLECTION_NAME).count
    print(f"В коллекции '{COLLECTION_NAME}' {count} точек.")


if __name__ == "__main__":
    main()
