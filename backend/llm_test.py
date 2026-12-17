"""
Check that the LLM works for the tasks the chatbot needs.
Run:  python -m backend.llm_test
"""
import time

from .app.chatbot.llm import get_llm
from .app.config import LLM_MODEL

TESTS = [
    ("Plain reply",
     "Reply with exactly one word: ready"),
    ("Hinglish to English keywords",
     "Rewrite this student question as short English search keywords for a college "
     "syllabus search. Output only the keywords.\n\n"
     "Question: 7th semester me deep learning ke kitne credits hain?"),
    ("Hindi to English keywords",
     "Rewrite this student question as short English search keywords for a college "
     "syllabus search. Output only the keywords.\n\n"
     "Question: \u0921\u0940\u092a \u0932\u0930\u094d\u0928\u093f\u0902\u0917 \u0915\u093e "
     "\u0938\u093f\u0932\u0947\u092c\u0938 \u0915\u094d\u092f\u093e \u0939\u0948?"),
    ("Question type",
     "Classify the question into exactly one label from: timetable, exam, scholarship, "
     "syllabus, admission, other. Output only the label.\n\n"
     "Question: scholarship form kab tak bharna hai?"),
]


def main() -> None:
    print(f"Model: {LLM_MODEL}\n")
    llm = get_llm()
    for name, prompt in TESTS:
        start = time.time()
        try:
            reply = llm.invoke(prompt)
            text = (reply.content or "").strip()
            status = "OK   " if text else "EMPTY"
            print(f"{status} {name} ({time.time() - start:.1f}s)\n      -> {text!r}\n")
        except Exception as error:
            print(f"FAIL  {name}\n      -> {type(error).__name__}: {str(error)[:200]}\n")


if __name__ == "__main__":
    main()