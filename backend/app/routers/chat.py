"""Chatbot API: ask a question, and let the admin review what students asked."""
import logging
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import get_optional_user, require_roles
from ..chatbot.graph import ask
from ..database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["Chatbot"])
admin_router = APIRouter(
    prefix="/admin/chat",
    tags=["Admin: Chatbot Logs"],
    dependencies=[Depends(require_roles(models.Role.super_admin))],
)

L = models.ChatLog
UNANSWERED_ROUTES = {"fallback", "error"}   # the bot had no answer, or it was not available

# ---------- Rate limit ----------
# Every question costs three model calls, and visitors need no login, so each
# person (or IP address) may ask only a limited number of questions per minute.
RATE_LIMIT = 20
RATE_WINDOW_SECONDS = 60
_hits: dict[str, deque] = defaultdict(deque)
_hits_lock = threading.Lock()


def rate_limit(request: Request, user: models.User | None = Depends(get_optional_user)) -> None:
    ip = request.client.host if request.client else "unknown"
    key = f"user:{user.id}" if user else f"ip:{ip}"
    now = time.monotonic()
    with _hits_lock:
        if len(_hits) > 5000:  # forget people who have gone quiet
            for stale in [k for k, w in _hits.items() if not w or now - w[-1] > RATE_WINDOW_SECONDS]:
                del _hits[stale]
        window = _hits[key]
        while window and now - window[0] > RATE_WINDOW_SECONDS:
            window.popleft()
        if len(window) >= RATE_LIMIT:
            retry_after = int(RATE_WINDOW_SECONDS - (now - window[0])) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many questions. Please wait a moment and try again.",
                headers={"Retry-After": str(retry_after)},
            )
        window.append(now)


# ---------- Ask the chatbot ----------
@router.post("", response_model=schemas.ChatResponse, dependencies=[Depends(rate_limit)])
def chat(data: schemas.ChatRequest,
         user: models.User | None = Depends(get_optional_user),
         db: Session = Depends(get_db)):
    """
    Ask the assistant a question. Visitors can ask without logging in. A logged-in
    student also gets personal answers (my timetable, my exams) from the profile.
    """
    try:
        result = ask(db, data.message, user)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception:
        logger.exception("The chatbot failed")
        db.rollback()
        raise HTTPException(status_code=503,
                            detail="The assistant is temporarily unavailable. Please try again in a moment.")

    answered = result.route not in UNANSWERED_ROUTES
    try:  # saving the log must never stop the student from getting the answer
        db.add(L(user_id=user.id if user else None,
                 question=" ".join(data.message.split()),
                 answer=result.answer, route=result.route,
                 answered=answered, latency_ms=result.latency_ms))
        db.commit()
    except Exception:
        logger.exception("Could not save the chat log")
        db.rollback()

    return schemas.ChatResponse(answer=result.answer, sources=result.sources, route=result.route,
                                answered=answered, latency_ms=result.latency_ms)


# ---------- Admin: what are students asking? ----------
@admin_router.get("/logs", response_model=list[schemas.ChatLogOut])
def list_logs(
    answered: bool | None = Query(default=None, description="False shows only the unanswered questions"),
    route: str | None = Query(default=None, pattern="^(rag|database|fallback|profile|greeting|other|error)$"),
    q: str | None = Query(default=None, description="Search inside the question"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(L)
    if answered is not None:
        stmt = stmt.where(L.answered.is_(answered))
    if route:
        stmt = stmt.where(L.route == route)
    if q:
        stmt = stmt.where(L.question.ilike(f"%{q.strip()}%"))
    return db.scalars(stmt.order_by(L.created_at.desc(), L.id.desc()).offset(skip).limit(limit)).all()


@admin_router.get("/stats", response_model=schemas.ChatStats)
def stats(days: int = Query(default=30, ge=1, le=365), db: Session = Depends(get_db)):
    """Numbers for the analytics dashboard. top_unanswered shows which information is missing."""
    since = datetime.utcnow() - timedelta(days=days)
    recent = L.created_at >= since

    total, answered, average_latency = db.execute(
        select(func.count(L.id),
               func.coalesce(func.sum(case((L.answered.is_(True), 1), else_=0)), 0),
               func.avg(L.latency_ms)).where(recent)).one()

    by_route = db.execute(select(L.route, func.count()).where(recent)
                          .group_by(L.route).order_by(func.count().desc())).all()
    top_unanswered = db.execute(
        select(func.lower(L.question), func.count())
        .where(recent, L.route == "fallback")
        .group_by(func.lower(L.question)).order_by(func.count().desc()).limit(10)).all()
    per_day = db.execute(select(func.date(L.created_at), func.count()).where(recent)
                         .group_by(func.date(L.created_at)).order_by(func.date(L.created_at))).all()

    return schemas.ChatStats(
        days=days,
        total_questions=total,
        answered=answered,
        unanswered=total - answered,
        answer_rate=round(answered * 100 / total, 1) if total else None,
        average_latency_ms=round(average_latency, 1) if average_latency is not None else None,
        by_route=[schemas.ChatCount(label=r or "unknown", count=c) for r, c in by_route],
        top_unanswered=[schemas.ChatCount(label=q, count=c) for q, c in top_unanswered],
        questions_per_day=[schemas.ChatCount(label=str(d), count=c) for d, c in per_day],
    )