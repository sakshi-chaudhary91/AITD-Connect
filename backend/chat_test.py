"""
Talk to the chatbot in the terminal.
Run:  python -m backend.chat_test
Type 'quit' to stop.
"""
from .app.chatbot.graph import ask
from .app.database import SessionLocal


def main() -> None:
    print("AITD Connect chatbot (type 'quit' to stop)\n")
    with SessionLocal() as db:
        while True:
            try:
                question = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if question.lower() in {"quit", "exit", "q"}:
                break
            if not question:
                continue
            try:
                result = ask(db, question)
            except ValueError as error:
                print(f"Bot: {error}\n")
                continue

            print(f"\nBot: {result.answer}")
            for source in result.sources:
                print(f"     Source: {source['title']}, page {source['page']}")
            print(f"     [route={result.route}  keywords={result.search_query!r}  {result.latency_ms:.0f} ms]")
            print("     steps: " + " > ".join(f"{name} {seconds}s" for name, seconds in result.trace) + "\n")


if __name__ == "__main__":
    main()