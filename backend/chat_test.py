"""
Talk to the chatbot in the terminal.
Run:  python -m backend.chat_test
      python -m backend.chat_test --email student@example.com   (chat as that student)
Type 'quit' to stop.
"""
import argparse

from sqlalchemy import select

from .app import models
from .app.chatbot.graph import ask, student_profile
from .app.database import SessionLocal


def main() -> None:
    parser = argparse.ArgumentParser(description="Chat with the AITD Connect assistant")
    parser.add_argument("--email", help="chat as this registered user")
    args = parser.parse_args()

    with SessionLocal() as db:
        user = None
        if args.email:
            user = db.scalar(select(models.User).where(models.User.email == args.email.lower()))
            if user is None:
                emails = db.scalars(select(models.User.email).order_by(models.User.id).limit(20)).all()
                print(f"No user found with the email {args.email}")
                print("Registered emails: " + (", ".join(emails) or "none"))
                return
            profile = student_profile(db, user)
            print(f"Chatting as {user.name} "
                  f"(department: {profile['department_code'] or 'not set'}, "
                  f"semester: {profile['semester'] or 'not set'})")
        else:
            print("Chatting as a visitor (not logged in)")
        print("Type 'quit' to stop\n")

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
                result = ask(db, question, user)
            except ValueError as error:
                print(f"Bot: {error}\n")
                continue

            print(f"\nBot: {result.answer}")
            for source in result.sources:
                page = f", page {source['page']}" if source["page"] else ""
                print(f"     Source: {source['title']}{page}")
            print(f"     [route={result.route}  keywords={result.search_query!r}  {result.latency_ms:.0f} ms]")
            print("     steps: " + " > ".join(f"{name} {seconds}s" for name, seconds in result.trace) + "\n")


if __name__ == "__main__":
    main()