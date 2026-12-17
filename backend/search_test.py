"""
Try the retriever from the terminal:
    python -m backend.search_test "deep learning credits"
"""
import sys

from .app.chatbot.retriever import get_retriever
from .app.database import SessionLocal


def main() -> None:
    query = " ".join(sys.argv[1:]).strip()
    if not query:
        print('Usage: python -m backend.search_test "your question"')
        return

    with SessionLocal() as db:
        retriever = get_retriever(db)
        print(f"Chunks indexed: {len(retriever)}")
        results = retriever.search(query, k=3)

    if not results:
        print("No matching chunks found.")
        return
    for rank, r in enumerate(results, start=1):
        preview = " ".join(r.text.split())[:260]
        print(f"\n#{rank}  score={r.score}  {r.title}  (page {r.page_number}, chunk id {r.chunk_id})")
        print(f"    {preview}")


if __name__ == "__main__":
    main()