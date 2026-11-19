import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app import auth as auth_module
from app import config as config_module
from app.database import get_session
from app.main import app
from app.models import AIAnalysis, AIJob, Allocation, StudyCard, User
from app.routes import feynman as feynman_module
from app.schemas import AnalysisResult
from app.services.math_generator import OPERATIONS, generate_question, generate_questions
from app.timeutil import current_week_start, utcnow


@pytest.fixture
def engine():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def client(engine):
    def override_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register(client, username):
    response = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": f"{username}@teste.com",
            "password": "senha123",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def create_card(client, subject_id=None, title="Cinemática"):
    if subject_id is None:
        subject_id = client.get("/api/subjects").json()[0]["id"]
    response = client.post(
        "/api/cards", json={"subject_id": subject_id, "title": title}
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_registration_login_and_isolation(client):
    register(client, "aluno1")
    card = create_card(client, title="Termoquímica")

    assert client.get("/api/cards").json()[0]["id"] == card["id"]
    client.post("/api/auth/logout")

    register(client, "aluno2")
    assert client.get("/api/cards").json() == []

    client.post("/api/auth/logout")
    response = client.post(
        "/api/auth/login", json={"username": "aluno1", "password": "senha123"}
    )
    assert response.status_code == 200
    assert client.get("/api/cards").json()[0]["title"] == "Termoquímica"


def test_areas_are_normalized(client):
    register(client, "aluno7")
    created = client.post("/api/areas", json={"name": " Matemática "})
    assert created.status_code == 201, created.text
    duplicate = client.post("/api/areas", json={"name": "matematica"})
    assert duplicate.status_code == 409

    subject = client.post(
        "/api/subjects",
        json={
            "name": "Álgebra",
            "area": "MATEMATICA",
            "color_hex": "#4F46E5",
            "difficulty": 3,
        },
    )
    assert subject.status_code == 201, subject.text
    assert subject.json()["area"] == "Matemática"
    assert [area["name"] for area in client.get("/api/areas").json()] == ["Matemática"]


def test_weeks_rules_and_three_week_review(client, engine):
    user = register(client, "aluno3")
    week = current_week_start()
    card = create_card(client)

    response = client.post(
        "/api/allocations",
        json={
            "card_id": card["id"],
            "week_start": week.isoformat(),
            "assigned_day": 0,
        },
    )
    assert response.status_code == 201, response.text

    current = client.get(f"/api/weeks/{week.isoformat()}").json()
    assert current["state"] == "current"
    assert current["days"][0]["items"][0]["title"] == "Cinemática"
    assert client.get("/api/cards").json()[0]["status"] == "backlog"

    allocation_id = current["days"][0]["items"][0]["allocation_id"]
    marked = client.post(f"/api/allocations/{allocation_id}/studied")
    assert marked.json()["studied"] is True
    assert client.get("/api/cards").json()[0]["status"] == "studying"

    review_week = week + timedelta(weeks=3)
    reviews = client.get(f"/api/weeks/{review_week.isoformat()}").json()
    review = reviews["days"][0]["items"][0]
    assert reviews["state"] == "future"
    assert review["is_review"] is True
    assert review["card_id"] == card["id"]

    future_allocation = client.post(
        "/api/allocations",
        json={
            "card_id": card["id"],
            "week_start": review_week.isoformat(),
            "assigned_day": 2,
        },
    )
    assert future_allocation.status_code == 400

    past_week = week - timedelta(weeks=1)
    with Session(engine) as session:
        past = Allocation(
            user_id=user["id"],
            card_id=card["id"],
            week_start=past_week,
            assigned_day=1,
            position_order=0,
        )
        session.add(past)
        session.commit()
        session.refresh(past)
        past_id = past.id

    blocked = client.patch(
        f"/api/allocations/{past_id}", json={"assigned_day": 3}
    )
    assert blocked.status_code == 400

    completed = client.post(f"/api/reviews/{review['source_allocation_id']}/complete")
    assert completed.status_code == 200
    reviews = client.get(f"/api/weeks/{review_week.isoformat()}").json()
    assert reviews["days"][0]["items"][0]["completed"] is True
    assert client.get("/api/cards").json()[0]["status"] == "mastered"


def test_feynman_notes_and_ai_gating(client):
    register(client, "aluno4")
    card = create_card(client)

    response = client.post(
        f"/api/cards/{card['id']}/notes", json={"content": "Explicação simples"}
    )
    assert response.status_code == 201, response.text
    notes = client.get(f"/api/cards/{card['id']}/notes").json()
    assert len(notes) == 1
    assert notes[0]["content"] == "Explicação simples"

    gated = client.post(f"/api/ai/analyze/{notes[0]['id']}")
    assert gated.status_code == 403


def test_math_game_scoring_and_records(client, engine):
    register(client, "aluno5")
    response = client.post(
        "/api/math/sessions",
        json={
            "mode": "fixed10",
            "operations": ["add"],
            "min_range": 1,
            "max_range": 10,
        },
    )
    assert response.status_code == 201, response.text
    session_data = response.json()
    assert len(session_data["questions"]) == 10

    with Session(engine) as db:
        from sqlmodel import select

        from app.models import MathQuestion

        correct = {
            question.id: question.correct_index
            for question in db.exec(
                select(MathQuestion).where(
                    MathQuestion.session_id == session_data["id"]
                )
            ).all()
        }

    for question in session_data["questions"]:
        answer = client.post(
            f"/api/math/sessions/{session_data['id']}/answers",
            json={
                "question_id": question["id"],
                "answer_index": correct[question["id"]],
                "elapsed_ms": 2000,
            },
        )
        assert answer.status_code == 200, answer.text
        assert answer.json()["correct"] is True

    summary = client.post(
        f"/api/math/sessions/{session_data['id']}/finish"
    ).json()
    assert summary["score"] > 0
    assert summary["correct_answers"] == 10
    assert summary["records"]["best_score"] == summary["score"]

    survival = client.post(
        "/api/math/sessions",
        json={
            "mode": "survival",
            "operations": ["add"],
            "min_range": 1,
            "max_range": 10,
        },
    ).json()
    with Session(engine) as db:
        from sqlmodel import select

        from app.models import MathQuestion

        question = db.exec(
            select(MathQuestion).where(
                MathQuestion.session_id == survival["id"]
            )
        ).first()
        wrong_index = (question.correct_index + 1) % 4
    result = client.post(
        f"/api/math/sessions/{survival['id']}/answers",
        json={
            "question_id": question.id,
            "answer_index": wrong_index,
            "elapsed_ms": 1000,
        },
    ).json()
    assert result["correct"] is False
    assert result["finished"] is True


def test_generator_alternatives():
    for operation in OPERATIONS:
        for _ in range(100):
            question = generate_questions(operation, 1, 20, 1)[0]
            assert len(question.alternatives) == 4
            assert len(set(question.alternatives)) == 4
            assert question.alternatives.count(question.correct) == 1
            assert question.correct >= 0


def test_fraction_questions_keep_exact_value():
    saw_decimal = False
    for _ in range(500):
        question = generate_question("fraction", 1, 1000)
        numerator, denominator, base = map(
            int, re.match(r"(\d+)/(\d+) de (\d+)", question.display).groups()
        )
        exact = round(base * numerator / denominator, 2)
        assert question.correct == exact
        assert question.alternatives.count(question.correct) == 1
        if not float(question.correct).is_integer():
            saw_decimal = True
    assert saw_decimal


def enable_ai_for(engine, username):
    with Session(engine) as db:
        user = db.exec(select(User).where(User.username == username)).first()
        user.ai_allowed = True
        db.add(user)
        db.commit()


def prepare_worker_test(client, engine, monkeypatch, username):
    monkeypatch.setattr(auth_module, "AI_ENABLED", True)
    monkeypatch.setattr(feynman_module, "AI_MODE", "worker")
    monkeypatch.setattr(feynman_module, "AI_WORKER_TOKEN", "worker-token")
    register(client, username)
    enable_ai_for(engine, username)
    card = create_card(client)
    note = client.post(
        f"/api/cards/{card['id']}/notes", json={"content": "Explicação simples"}
    ).json()
    return card, note


def test_worker_claim_result_and_mastery(client, engine, monkeypatch):
    card, note = prepare_worker_test(client, engine, monkeypatch, "aluno_worker")
    monkeypatch.setattr(feynman_module, "AI_AUTO_MASTERY", True)
    monkeypatch.setattr(feynman_module, "AI_MASTERY_THRESHOLD", 8)
    headers = {"Authorization": "Bearer worker-token"}

    analyzed = client.post(f"/api/ai/analyze/{note['id']}")
    assert analyzed.status_code == 202, analyzed.text
    job_id = analyzed.json()["id"]
    assert analyzed.json()["status"] == "pending"

    assert client.get("/api/ai/worker/claim").status_code == 401
    card_detail = next(
        item for item in client.get("/api/cards").json() if item["id"] == card["id"]
    )
    claim = client.get("/api/ai/worker/claim", headers=headers).json()
    assert claim["job_id"] == job_id
    assert claim["title"] == card["title"]
    assert claim["subject"] == card_detail["subject"]["name"]
    assert claim["content"] == "Explicação simples"
    assert client.get("/api/ai/worker/claim", headers=headers).json()["job_id"] is None

    with Session(engine) as db:
        job = db.get(AIJob, job_id)
        assert job.attempts == 1
        job.lease_until = utcnow() - timedelta(minutes=1)
        db.add(job)
        db.commit()

    reclaimed = client.get("/api/ai/worker/claim", headers=headers).json()
    assert reclaimed["job_id"] == job_id
    with Session(engine) as db:
        assert db.get(AIJob, job_id).attempts == 2

    result = {
        "score": 9,
        "strengths": "Clareza",
        "improvements": "Exemplo",
        "recommendations": "Praticar",
    }
    submitted = client.post(f"/api/ai/worker/{job_id}/result", headers=headers, json=result)
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "done"

    status = client.get(f"/api/ai/jobs/{job_id}").json()
    assert status["status"] == "done"
    assert status["result"]["score"] == 9
    with Session(engine) as db:
        analysis = db.exec(
            select(AIAnalysis).where(AIAnalysis.note_id == note["id"])
        ).first()
        assert analysis.score == 9
        assert db.get(StudyCard, card["id"]).status == "mastered"


def test_worker_fail_requeues_or_marks_error(client, engine, monkeypatch):
    _, note = prepare_worker_test(client, engine, monkeypatch, "aluno_worker_fail")
    headers = {"Authorization": "Bearer worker-token"}
    job_id = client.post(f"/api/ai/analyze/{note['id']}").json()["id"]

    assert client.get("/api/ai/worker/claim", headers=headers).json()["job_id"] == job_id
    requeued = client.post(
        f"/api/ai/worker/{job_id}/fail",
        headers=headers,
        json={"error": "LM Studio fora do ar", "requeue": True},
    )
    assert requeued.json()["status"] == "pending"
    assert client.get("/api/ai/worker/claim", headers=headers).json()["job_id"] == job_id

    failed = client.post(
        f"/api/ai/worker/{job_id}/fail",
        headers=headers,
        json={"error": "JSON inválido", "requeue": False},
    )
    assert failed.json()["status"] == "error"
    assert client.get(f"/api/ai/jobs/{job_id}").json()["error"] == "JSON inválido"
    assert client.get("/api/ai/worker/claim", headers=headers).json()["job_id"] is None


def test_local_mode_still_runs_provider(client, engine, monkeypatch):
    monkeypatch.setattr(auth_module, "AI_ENABLED", True)
    monkeypatch.setattr(feynman_module, "AI_MODE", "local")
    monkeypatch.setattr(feynman_module, "engine", engine)
    register(client, "aluno_local")
    enable_ai_for(engine, "aluno_local")
    card = create_card(client)
    note = client.post(
        f"/api/cards/{card['id']}/notes", json={"content": "Explicação local"}
    ).json()

    class FakeProvider:
        def analyze(self, title, subject, content):
            return AnalysisResult(
                score=7,
                strengths="Bom",
                improvements="Melhorar",
                recommendations="Rever",
            )

    monkeypatch.setattr(feynman_module, "get_provider", lambda: FakeProvider())
    job_id = client.post(f"/api/ai/analyze/{note['id']}").json()["id"]
    status = client.get(f"/api/ai/jobs/{job_id}").json()
    assert status["status"] == "done"
    assert status["result"]["score"] == 7


def test_database_url_normalization():
    assert config_module.normalize_database_url(
        "postgres://user:pass@host:6543/kerno"
    ) == "postgresql+psycopg://user:pass@host:6543/kerno?sslmode=require"
    assert config_module.normalize_database_url(
        "postgresql://user:pass@host:6543/kerno?pgbouncer=true"
    ) == "postgresql+psycopg://user:pass@host:6543/kerno?pgbouncer=true&sslmode=require"
    assert config_module.normalize_database_url(
        "postgresql+psycopg://user:pass@host/kerno?sslmode=disable"
    ) == "postgresql+psycopg://user:pass@host/kerno?sslmode=disable"
    assert config_module.normalize_database_url("sqlite:///study.db") == "sqlite:///study.db"


def test_database_setup_flag(monkeypatch):
    monkeypatch.setattr(config_module, "DATABASE_URL", "sqlite:///study.db")
    monkeypatch.setattr(config_module, "DB_SETUP_ON_STARTUP", "auto")
    assert config_module.should_setup_database() is True

    monkeypatch.setattr(config_module, "DATABASE_URL", "postgresql+psycopg://host/kerno")
    assert config_module.should_setup_database() is False

    monkeypatch.setattr(config_module, "DB_SETUP_ON_STARTUP", "true")
    assert config_module.should_setup_database() is True

    monkeypatch.setattr(config_module, "DB_SETUP_ON_STARTUP", "false")
    assert config_module.should_setup_database() is False


def test_health_endpoint(client):
    assert client.get("/health").json() == {"status": "ok"}
