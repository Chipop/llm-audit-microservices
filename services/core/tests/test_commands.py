import csv
import io

import pytest
from django.core.management import call_command
from django.db import OperationalError

from audit import clients
from audit.management.commands import run_worker as run_worker_module
from audit.models import Answer, HumanLabel, Run, Score, TestCase

from .conftest import FIXTURE, make_mock_client


def run_worker(monkeypatch, **mock_kwargs):
    calls = []
    monkeypatch.setattr(clients, "build_client", lambda: make_mock_client(calls=calls, **mock_kwargs))
    call_command("run_worker", "--once")
    return calls


@pytest.mark.django_db
def test_load_testset_is_idempotent():
    out = io.StringIO()
    call_command("load_testset", str(FIXTURE), stdout=out)
    assert TestCase.objects.count() == 6
    assert "6 créées" in out.getvalue()
    out = io.StringIO()
    call_command("load_testset", str(FIXTURE), stdout=out)
    assert TestCase.objects.count() == 6
    assert "6 mises à jour" in out.getvalue()
    case = TestCase.objects.get(pair_id=1, language="ary")
    assert "الوراق" in case.question and case.set_version == "v1"


@pytest.mark.django_db
def test_load_testset_rejects_bad_header(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(Exception, match="Colonnes manquantes"):
        call_command("load_testset", str(bad))


@pytest.mark.django_db
def test_worker_processes_a_run(testset, monkeypatch):
    run = Run.objects.create(call_limit=400)
    calls = run_worker(monkeypatch)
    run.refresh_from_db()
    assert run.status == "done" and run.error == ""
    assert run.assistant_provider == "fake" and run.judge_provider == "fake"
    assert run.calls_used == 0  # fake providers are not paid calls, so not counted
    assert Answer.objects.filter(run=run).count() == 6
    assert Score.objects.count() == 18
    assert calls.count("/answer") == 6 and calls.count("/score") == 6
    dl = Score.objects.filter(scorer="dl").first()
    assert dl.similarity == pytest.approx(0.81)


@pytest.mark.django_db
def test_worker_counts_paid_judge_calls(testset, monkeypatch):
    run = Run.objects.create(call_limit=400)
    run_worker(monkeypatch, assistant_provider="claude", judge_provider="claude")
    run.refresh_from_db()
    assert run.calls_used == 12


@pytest.mark.django_db
def test_worker_respects_language_filter(testset, monkeypatch):
    run = Run.objects.create(languages="ary")
    run_worker(monkeypatch)
    assert set(Answer.objects.filter(run=run).values_list("test_case__language", flat=True)) == {"ary"}


@pytest.mark.django_db
def test_worker_budget_stop(testset, monkeypatch):
    run = Run.objects.create(call_limit=5)
    run_worker(monkeypatch, assistant_provider="claude", judge_provider="claude")
    run.refresh_from_db()
    assert run.status == "done"
    assert run.error == "budget atteint"
    assert run.calls_used == 4
    assert Answer.objects.filter(run=run).count() == 2


@pytest.mark.django_db
def test_worker_stores_assistant_error_and_continues(testset, monkeypatch):
    run = Run.objects.create()
    run_worker(monkeypatch, fail_assistant_for="passeport")
    run.refresh_from_db()
    assert run.status == "done"
    failed = Answer.objects.filter(run=run).exclude(error="")
    assert failed.count() == 1
    assert failed.first().scores.count() == 0
    assert Answer.objects.filter(run=run).count() == 6


@pytest.mark.django_db
def test_worker_skips_cancelled_and_resumes_running(testset, monkeypatch):
    cancelled = Run.objects.create(status="cancelled")
    resumed = Run.objects.create(status="running")
    case = TestCase.objects.order_by("pair_id", "language").first()
    Answer.objects.create(run=resumed, test_case=case, answer_text="déjà là")
    calls = run_worker(monkeypatch)
    cancelled.refresh_from_db()
    resumed.refresh_from_db()
    assert cancelled.status == "cancelled" and not cancelled.answers.exists()
    assert resumed.status == "done"
    assert resumed.answers.count() == 6
    assert calls.count("/answer") == 5


@pytest.mark.django_db
def test_worker_marks_failed_on_unexpected_exception(testset, monkeypatch):
    run = Run.objects.create()
    monkeypatch.setattr(clients, "build_client", lambda: make_mock_client())

    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr("audit.management.commands.run_worker.Command._process_case", boom)
    call_command("run_worker", "--once")
    run.refresh_from_db()
    assert run.status == "failed" and "boom" in run.error


@pytest.mark.django_db
def test_worker_waits_for_the_database_and_resumes_the_run(testset, monkeypatch):
    run = Run.objects.create()
    calls, sleeps = [], []
    monkeypatch.setattr(clients, "build_client", lambda: make_mock_client(calls=calls))
    monkeypatch.setattr("prometheus_client.start_http_server", lambda port: None)
    monkeypatch.setattr(run_worker_module.signal, "signal", lambda *a: None)
    worker = run_worker_module.Command()
    process_case, outages = worker._process_case, [1, 1]

    def lose_database_once(*args):
        process_case(*args)
        if len(calls) == 4:  # two answers stored, then the connection drops
            raise OperationalError("connection timeout expired")

    def sleep(seconds):
        sleeps.append(seconds)
        if Run.objects.get(pk=run.pk).status == "done":
            worker.stop_requested = True

    def step():
        if sleeps and outages:  # still down for two more attempts
            outages.pop()
            raise OperationalError("connection refused")
        return real_step()

    real_step = worker._step
    monkeypatch.setattr(worker, "_process_case", lose_database_once)
    monkeypatch.setattr(worker, "_step", step)
    monkeypatch.setattr(run_worker_module.time, "sleep", sleep)
    # A real close would end the transaction this test runs in.
    monkeypatch.setattr(run_worker_module.connection, "close", lambda: None)
    call_command(worker)

    run.refresh_from_db()
    assert run.status == "done" and run.error == ""
    assert run.answers.count() == 6
    assert calls.count("/answer") == 6  # stored answers are not asked again
    assert sleeps == [1, 2, 4, 3.0]  # backoff, then the normal poll


@pytest.mark.django_db
def test_export_import_round_trip(testset, monkeypatch, tmp_path):
    run = Run.objects.create()
    run_worker(monkeypatch)
    out = tmp_path / "export.csv"
    call_command("export_answers", "--run", "A-0001", "--out", str(out))
    with open(out, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 6
    assert list(rows[0]) == [
        "answer_id", "run_id", "pair_id", "language", "category", "question", "expected",
        "answer", "human_verdict", "ml_verdict", "dl_verdict", "judge_verdict", "dl_similarity",
    ]
    assert rows[0]["human_verdict"] == "" and rows[0]["judge_verdict"] == "pass"
    assert rows[0]["dl_similarity"] == "0.81"

    rows[0]["human_verdict"] = "pass"
    rows[1]["human_verdict"] = "FAIL"
    rows[2]["human_verdict"] = "peut-être"
    rows[3]["answer_id"] = "99999"
    rows[3]["human_verdict"] = "pass"
    labelled = tmp_path / "labelled.csv"
    with open(labelled, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    stdout = io.StringIO()
    call_command("import_labels", str(labelled), stdout=stdout)
    assert HumanLabel.objects.count() == 2
    assert "2 créées" in stdout.getvalue() and "2 rejetées" in stdout.getvalue()
    # second import updates instead of duplicating
    call_command("import_labels", str(labelled), stdout=io.StringIO())
    assert HumanLabel.objects.count() == 2
    assert HumanLabel.objects.get(answer_id=int(rows[1]["answer_id"])).verdict == "fail"
    # labels now appear in a new export
    call_command("export_answers", "--run", "A-0001", "--out", str(out))
    with open(out, encoding="utf-8-sig", newline="") as f:
        assert sum(1 for r in csv.DictReader(f) if r["human_verdict"]) == 2
    assert run.answers.count() == 6


@pytest.mark.django_db
def test_ensure_admin_is_idempotent(monkeypatch):
    from django.contrib.auth import get_user_model

    monkeypatch.setenv("ADMIN_USERNAME", "chef")
    monkeypatch.setenv("ADMIN_PASSWORD", "one-test-pw")
    call_command("ensure_admin", stdout=io.StringIO())
    monkeypatch.setenv("ADMIN_PASSWORD", "two-test-pw")
    call_command("ensure_admin", stdout=io.StringIO())
    users = get_user_model().objects.filter(username="chef")
    assert users.count() == 1 and users.first().check_password("two-test-pw")


@pytest.mark.django_db
def test_bootstrap(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "chef")
    monkeypatch.setenv("ADMIN_PASSWORD", "one-test-pw")
    call_command("bootstrap", "--testset", str(FIXTURE), stdout=io.StringIO())
    call_command("bootstrap", "--testset", str(FIXTURE), stdout=io.StringIO())
    assert TestCase.objects.count() == 6


def test_parse_scoring_skips_failed_scorer():
    from audit.clients import parse_scoring

    reply = parse_scoring({"results": [
        {"scorer": "ml", "verdict": "pass", "confidence": 0.7, "reason": "", "latency_ms": 1,
         "cost_usd": 0, "version": "ml", "error": ""},
        {"scorer": "llm_judge", "verdict": "fail", "confidence": 0, "reason": "Erreur", "latency_ms": 1,
         "cost_usd": 0, "version": "j", "provider": "anthropic", "error": "Timeout: x"},
    ]})
    assert [s.scorer for s in reply.scores] == ["ml"]
