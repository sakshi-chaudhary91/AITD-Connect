from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import UPLOAD_DIR
from .database import Base, engine
from . import models  # noqa: F401  (tables register hoti hain)
from .routers import auth_router, departments, notices
from .routers import auth_router, departments, notices, events, faculty
from .routers import auth_router, departments, notices, events, faculty, subjects
from .routers import auth_router, departments, notices, events, faculty, subjects, timetable, exams
from .routers import (auth_router, departments, notices, events, faculty,
                      subjects, timetable, exams, scholarships, courses)
from .routers import (auth_router, departments, notices, events, faculty,
                      subjects, timetable, exams, scholarships, courses,
                      hostels, infrastructure, enquiries)
from .routers import (auth_router, departments, notices, events, faculty,
                      subjects, timetable, exams, scholarships, courses,
                      hostels, infrastructure, enquiries, admin_users)
from .routers import (auth_router, departments, notices, events, faculty,
                      subjects, timetable, exams, scholarships, courses,
                      hostels, infrastructure, enquiries, admin_users, documents)


Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AITD Connect API",
    version="0.1.0",
    description="Dr. Ambedkar Institute of Technology for Divyangjan, Kanpur: "
                "unified campus information platform with AI chatbot.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # deployment se pehle specific domain pe limit karenge
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(departments.router)
app.include_router(notices.router)
app.include_router(events.router)
app.include_router(faculty.router)
app.include_router(subjects.router)
app.include_router(timetable.router)
app.include_router(exams.router)
app.include_router(scholarships.router)
app.include_router(courses.router)
app.include_router(hostels.router)
app.include_router(infrastructure.router)
app.include_router(enquiries.router)
app.include_router(admin_users.router)
app.include_router(documents.router)



# Uploaded PDFs yahan se khulenge: http://127.0.0.1:8000/files/<naam>.pdf
app.mount("/files", StaticFiles(directory=UPLOAD_DIR), name="files")


@app.get("/", tags=["Root"])
def root():
    return {"project": "AITD Connect", "status": "running"}