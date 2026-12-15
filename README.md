# AITD Connect

AI-powered unified campus information platform for **Dr. Ambedkar Institute of Technology for Divyangjan, Kanpur**.

College information is usually scattered across notice boards, WhatsApp groups and PDFs. AITD Connect brings it into one searchable, personalized platform for current students and prospective students, with an AI chatbot that answers questions directly from official college documents.

> **Status:** Work in progress. Backend foundation (auth, departments, notices) is complete.

## Features

### Current students
- Notices with filters (category, department, semester) and search
- Personalized notices for the logged-in student's branch and semester
- Events, syllabus, timetable, exam schedule, scholarship deadlines (in progress)
- Faculty directory (in progress)

### Prospective students
- Admission process, fees, hostel and infrastructure details (planned)
- Online enquiry form and eligibility checker (planned)

### AI chatbot (planned)
- LangGraph workflow that routes each question to the database (exact data such as deadlines) or to a RAG pipeline (notice and syllabus PDFs) with source citations
- Hybrid retrieval (ChromaDB + BM25 + RRF), Hindi / Hinglish / English
- Voice input and output (Whisper + Edge-TTS)
- Fallback to "contact the office" when the answer is not found

### Accessibility-first (planned)
- Voice interaction, screen-reader friendly pages, high-contrast mode and font size control

## Tech stack

| Layer | Technology |
|---|---|
| Backend | FastAPI, SQLAlchemy, SQLite |
| Auth | JWT, role-based access (student, faculty, dept admin, super admin) |
| Chatbot | LangChain, LangGraph, ChromaDB, BM25, Groq (LLaMA 3), Sentence Transformers |
| Voice | Whisper (STT), Edge-TTS |
| Frontend | HTML, CSS, JavaScript |
| Notifications / Analytics | APScheduler, Pandas, Plotly |

## Project structure

```
AITD Connect/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI app
│   │   ├── config.py        # settings from .env
│   │   ├── database.py      # SQLAlchemy setup
│   │   ├── models.py        # database tables
│   │   ├── schemas.py       # request/response models
│   │   ├── auth.py          # password hashing, JWT, role checks
│   │   ├── routers/         # API endpoints
│   │   ├── chatbot/         # LangGraph + RAG (in progress)
│   │   └── services/        # notifications, voice
│   └── seed.py              # departments + admin account
├── frontend/
├── tests/
└── requirements.txt
```

## Getting started

```bash
# 1. Clone
git clone https://github.com/<your-username>/aitd-connect.git
cd aitd-connect

# 2. Virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Mac / Linux

# 3. Install
python -m pip install -r requirements.txt

# 4. Configure
copy .env.example .env         # then edit .env and add your keys

# 5. Create departments and the admin account
python -m backend.seed

# 6. Run
python -m uvicorn backend.app.main:app --reload
```

Open **http://127.0.0.1:8000/docs** for the interactive API documentation.

## API overview

| Endpoint | Description |
|---|---|
| `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | Student registration, login, profile |
| `GET /departments` | List departments (admin can add, edit, delete) |
| `GET /notices` | Notices with filters and search |
| `GET /notices/mine` | Notices for the logged-in student |
| `POST /notices` | Post a notice with optional PDF (admin / faculty) |

## Roadmap

- [x] Project setup, database models (15 tables)
- [x] JWT authentication with roles
- [x] Departments API
- [x] Notices API with PDF upload, filters and search
- [ ] Events, faculty, syllabus, timetable, exams, scholarships APIs
- [ ] Admission section (courses, fees, hostel, enquiries)
- [ ] LangGraph chatbot with hybrid RAG and voice
- [ ] Email notifications and deadline reminders
- [ ] Frontend and admin panel
- [ ] Analytics dashboard, tests, deployment

## Author

**Sakshi Chaudhary**, B.Tech CSE (AI & ML), Dr. Ambedkar Institute of Technology for Divyangjan, Kanpur.