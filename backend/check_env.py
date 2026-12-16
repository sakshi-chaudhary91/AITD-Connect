"""
Chatbot ki libraries aur Groq key check karta hai.
Chalao:  python -m backend.check_env
"""
import importlib

MODULES = [
    "langchain",
    "langchain_core",
    "langgraph",
    "langchain_groq",
    "chromadb",
    "langchain_chroma",
    "sentence_transformers",   # isme torch bhi load hota hai, thoda time lagega
    "langchain_huggingface",
    "rank_bm25",
    "fitz",                    # PyMuPDF
    "pytesseract",
    "edge_tts",
    "apscheduler",
]

print("=== Library import check ===")
failed = []
for name in MODULES:
    try:
        importlib.import_module(name)
        print(f"OK    {name}")
    except Exception as e:
        failed.append(name)
        print(f"FAIL  {name}  ->  {type(e).__name__}: {str(e)[:120]}")

print("\n=== Groq check ===")
from backend.app.config import GROQ_API_KEY, LLM_MODEL

if not GROQ_API_KEY:
    print("SKIP  GROQ_API_KEY .env me khaali hai")
else:
    try:
        from langchain_groq import ChatGroq
        llm = ChatGroq(model=LLM_MODEL, api_key=GROQ_API_KEY, temperature=0)
        reply = llm.invoke("Reply with exactly one word: ready")
        print(f"OK    Groq ({LLM_MODEL}) replied: {reply.content.strip()}")
    except Exception as e:
        print(f"FAIL  Groq  ->  {type(e).__name__}: {str(e)[:200]}")

print("\n=== Summary ===")
print("Sab libraries OK" if not failed else f"Failed: {failed}")