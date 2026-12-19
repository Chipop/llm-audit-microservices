import pytest
from django.core.management import call_command
from django.urls import reverse

from audit import clients, stats
from audit.models import Answer, HumanLabel, Run

from .conftest import make_mock_client


def populated(monkeypatch, assistant="fake", judge="fake", **run_kwargs):
    run = Run.objects.create(**run_kwargs)
    monkeypatch.setattr(clients, "build_client", lambda: make_mock_client(assistant, judge))
    call_command("run_worker", "--once")
    run.refresh_from_db()
    return run


PAGES = ["audit:list", "audit:new", "audit:evaluators"]


@pytest.mark.django_db
@pytest.mark.parametrize("name", PAGES)
def test_login_required(client, name):
    response = client.get(reverse(name))
    assert response.status_code == 302 and response["Location"].startswith("/login/")


@pytest.mark.django_db
def test_login_page_and_login_flow(client):
    from django.contrib.auth import get_user_model

    get_user_model().objects.create_user("auditeur", password="pw-test-only")
    page = client.get("/login/")
    assert page.status_code == 200
    html = page.content.decode()
    for text in ("LLM-Audit", "Évaluer un assistant IA", "Identifiant", "Mot de passe", "Se connecter"):
        assert text in html
    response = client.post("/login/", {"username": "auditeur", "password": "pw-test-only"})
    assert response.status_code == 302 and response["Location"] == "/"


@pytest.mark.django_db
def test_pages_render_without_data(logged_client):
    for name in PAGES:
        assert logged_client.get(reverse(name)).status_code == 200
    html = logged_client.get(reverse("audit:evaluators")).content.decode()
    assert "import_labels" in html and "human_verdict" in html and "Kappa par" not in html


@pytest.mark.django_db
def test_new_run_creates_queued_run(logged_client, testset):
    page = logged_client.get(reverse("audit:new")).content.decode()
    assert "Appels maximum" in page and "6 questions" in page
    response = logged_client.post(
        reverse("audit:new"), {"mode": "naive", "languages": ["ary"], "call_limit": "50"}
    )
    run = Run.objects.get()
    assert response.status_code == 302 and response["Location"] == f"/audits/{run.number}/"
    assert (run.status, run.mode, run.languages, run.call_limit) == ("queued", "naive", "ary", 50)


@pytest.mark.django_db
def test_new_run_requires_a_language(logged_client, testset):
    response = logged_client.post(reverse("audit:new"), {"mode": "strict", "call_limit": "50"})
    assert response.status_code == 200 and Run.objects.count() == 0


@pytest.mark.django_db
def test_detail_pages_and_fake_banner(logged_client, testset, monkeypatch):
    run = populated(monkeypatch)
    listing = logged_client.get(reverse("audit:list")).content.decode()
    assert "A-0001" in listing and "Terminé" in listing
    page = logged_client.get(reverse("audit:detail", args=[run.number]))
    html = page.content.decode()
    assert page.status_code == 200
    assert "LLM factice" in html and "Écart FR / darija" in html
    assert "4 / 4" in html  # factual pass by judge
    for key, expected in (("all", 6), ("fail", 2), ("disagree", 2)):
        resp = logged_client.get(reverse("audit:detail", args=[run.number]), {"f": key})
        assert resp.status_code == 200 and len(resp.context["rows"]) == expected
    answer = Answer.objects.filter(run=run).first()
    detail = logged_client.get(reverse("audit:answer", args=[run.number, answer.pk]))
    assert detail.status_code == 200 and "bon" in detail.content.decode()


@pytest.mark.django_db
def test_real_providers_have_no_banner(logged_client, testset, monkeypatch):
    run = populated(monkeypatch, "claude", "claude")
    html = logged_client.get(reverse("audit:detail", args=[run.number])).content.decode()
    assert "LLM factice" not in html


@pytest.mark.django_db
def test_active_run_refreshes_and_can_be_cancelled(logged_client, testset):
    run = Run.objects.create()
    html = logged_client.get(reverse("audit:detail", args=[run.number])).content.decode()
    assert 'http-equiv="refresh"' in html
    assert logged_client.get(reverse("audit:cancel", args=[run.number])).status_code == 405
    logged_client.post(reverse("audit:cancel", args=[run.number]))
    run.refresh_from_db()
    assert run.status == "cancelled"
    html = logged_client.get(reverse("audit:detail", args=[run.number])).content.decode()
    assert 'http-equiv="refresh"' not in html


@pytest.mark.django_db
def test_export_download(logged_client, testset, monkeypatch):
    run = populated(monkeypatch)
    response = logged_client.get(reverse("audit:export", args=[run.number]))
    assert response.status_code == 200 and response["Content-Type"].startswith("text/csv")
    assert "attachment" in response["Content-Disposition"]
    assert response.content.decode("utf-8-sig").startswith("answer_id,run_id")


@pytest.mark.django_db
def test_evaluators_with_labels(logged_client, testset, monkeypatch):
    run = populated(monkeypatch)
    for i, answer in enumerate(Answer.objects.filter(run=run)):
        HumanLabel.objects.create(answer=answer, verdict="pass" if i % 3 else "fail")
    response = logged_client.get(reverse("audit:evaluators"))
    html = response.content.decode()
    assert response.status_code == 200
    assert "6 réponses" in html and "<svg" in html and "Matrice de confusion" in html
    assert "Petit échantillon" in html and "Darija" in html
    data = stats.evaluators()
    assert data["n_labelled"] == 6 and len(data["scorers"]) == 3
    assert sum(data["matrix"].values()) == 6


@pytest.mark.django_db
def test_run_summary_gap(testset, monkeypatch):
    run = populated(monkeypatch)
    summary = stats.run_summary(run)
    assert summary["gap_points"] == 0
    assert summary["factual"]["total"] == 4 and summary["median_latency_ms"] == 120


@pytest.mark.django_db
def test_health_and_meta(client, logged_client):
    anonymous = type(client)()
    assert anonymous.get("/health/live").json() == {"status": "ok"}
    assert anonymous.get("/health/ready").json() == {"status": "ok"}
    assert anonymous.get("/metrics").status_code == 200
    assert logged_client.get("/api/v1/meta").json()["service"] == "core"


@pytest.mark.django_db
def test_ready_returns_503_when_db_fails(client, monkeypatch):
    class Broken:
        def cursor(self):
            raise RuntimeError("down")

    monkeypatch.setattr("audit.views.connection", Broken())
    assert client.get("/health/ready").status_code == 503
    assert client.get("/health/live").status_code == 200
