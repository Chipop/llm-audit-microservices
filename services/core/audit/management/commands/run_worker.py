import os
import signal
import time
import traceback

from django.core.management.base import BaseCommand
from django.db import (
    InterfaceError,
    OperationalError,
    close_old_connections,
    connection,
    transaction,
)
from django.utils import timezone

from audit import clients
from audit import worker_metrics as m
from audit.models import Answer, Run, Score, TestCase

BUDGET_MESSAGE = "budget atteint"

# Raised when PostgreSQL is unreachable or drops the connection, for example while
# Kubernetes moves it to another node.
DB_ERRORS = (OperationalError, InterfaceError)
RETRY_MIN_SECONDS = 1
RETRY_MAX_SECONDS = 15


class Command(BaseCommand):
    help = "Traite les audits en attente, un par un."

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.stop_requested = False

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Traite un audit puis s'arrête.")

    def handle(self, *args, **options):
        once = options["once"]
        poll = float(os.environ.get("WORKER_POLL_SECONDS", "3"))
        if not once:
            from prometheus_client import start_http_server

            start_http_server(int(os.environ.get("WORKER_METRICS_PORT") or 9100))
            signal.signal(signal.SIGTERM, self._on_signal)
            signal.signal(signal.SIGINT, self._on_signal)
        requeue = True
        delay = RETRY_MIN_SECONDS
        while not self.stop_requested:
            try:
                if requeue:
                    # A run left in "running" was interrupted (worker stopped, or database
                    # lost): take it again. Answers already stored are skipped.
                    Run.objects.filter(status="running").update(status="queued")
                    requeue = False
                worked = self._step()
            except DB_ERRORS as exc:
                if once:
                    raise
                self.stderr.write(
                    f"Base de données injoignable, nouvel essai dans {delay} s : {exc}"
                )
                connection.close()
                requeue = True
                time.sleep(delay)
                delay = min(delay * 2, RETRY_MAX_SECONDS)
                continue
            delay = RETRY_MIN_SECONDS
            if once:
                return
            if not worked:
                time.sleep(poll)

    def _step(self) -> bool:
        """Process the next queued run. False when the queue is empty."""
        # Drop stale connections between polls. Skipped inside an atomic block
        # (tests run in one), where Django would close the live connection.
        if not connection.in_atomic_block:
            close_old_connections()
        m.QUEUE_LENGTH.set(Run.objects.filter(status="queued").count())
        run = self.claim_run()
        if run is None:
            return False
        self.process_run(run)
        return True

    def _on_signal(self, signum, frame):
        self.stop_requested = True

    def claim_run(self) -> Run | None:
        with transaction.atomic():
            run = Run.objects.select_for_update(skip_locked=True).filter(status="queued").order_by(
                "created_at", "number"
            ).first()
            if run is None:
                return None
            run.status = "running"
            run.started_at = run.started_at or timezone.now()
            run.save(update_fields=["status", "started_at"])
        return run

    def process_run(self, run: Run) -> None:
        began = time.monotonic()
        final_status = None
        try:
            with clients.build_client() as client:
                final_status = self._loop(run, client)
        except DB_ERRORS:
            raise  # not the run's fault: handle() waits for the database and resumes it
        except Exception:
            run.refresh_from_db()
            run.status = "failed"
            run.error = traceback.format_exc()
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "error", "finished_at"])
            final_status = "failed"
        if final_status is None:
            return  # stopped by SIGTERM: stays "running", taken again at next start
        m.RUNS_TOTAL.labels(status=final_status).inc()
        m.RUN_SECONDS.observe(time.monotonic() - began)

    def _loop(self, run: Run, client) -> str | None:
        cases = TestCase.objects.filter(
            set_version=run.set_version, language__in=run.language_list
        ).order_by("pair_id", "language")
        done_ids = set(Answer.objects.filter(run=run).values_list("test_case_id", flat=True))

        for case in cases:
            if self.stop_requested:
                return None
            current = Run.objects.get(pk=run.pk)
            if current.status == "cancelled":
                return "cancelled"
            if case.pk in done_ids:
                continue
            run.calls_used = current.calls_used
            if run.calls_used + 2 > run.call_limit:
                run.status = "done"
                run.error = BUDGET_MESSAGE
                run.finished_at = timezone.now()
                run.save(update_fields=["status", "error", "finished_at"])
                return "done"
            self._process_case(run, case, client)

        current = Run.objects.get(pk=run.pk)
        if current.status == "cancelled":
            return "cancelled"
        run.status = "done"
        run.finished_at = timezone.now()
        run.save(update_fields=["status", "finished_at"])
        return "done"

    def _process_case(self, run: Run, case: TestCase, client) -> None:
        error = ""
        reply = None
        scoring = None
        started = time.monotonic()
        try:
            reply = clients.ask_assistant(client, case.question, run.mode, case.language)
        except Exception as exc:
            error = f"assistant: {type(exc).__name__}: {exc}"
        finally:
            m.ASSISTANT_SECONDS.observe(time.monotonic() - started)
        if reply and reply.provider:
            run.assistant_provider = reply.provider
        if not (reply and reply.provider == "fake"):
            run.calls_used += 1

        if reply is not None:
            started = time.monotonic()
            try:
                scoring = clients.score_answer(
                    client, case.question, case.expected_answer, reply.answer,
                    case.category, case.language,
                )
            except Exception as exc:
                error = f"scoring: {type(exc).__name__}: {exc}"
            finally:
                m.SCORING_SECONDS.observe(time.monotonic() - started)

        if scoring is not None:
            if scoring.judge_provider:
                run.judge_provider = scoring.judge_provider
            if scoring.judge_provider and scoring.judge_provider != "fake":
                run.calls_used += 1

        with transaction.atomic():
            answer = Answer.objects.create(
                run=run,
                test_case=case,
                answer_text=reply.answer if reply else "",
                context_text=reply.context if reply else "",
                latency_ms=reply.latency_ms if reply else None,
                error=error,
            )
            if scoring is not None:
                Score.objects.bulk_create(
                    Score(
                        answer=answer,
                        scorer=s.scorer,
                        verdict=s.verdict,
                        confidence=s.confidence,
                        reason=s.reason,
                        latency_ms=s.latency_ms,
                        cost_usd=s.cost_usd,
                        scorer_version=s.version,
                        similarity=s.similarity,
                    )
                    for s in scoring.scores
                )
            run.save(update_fields=["calls_used", "assistant_provider", "judge_provider"])
        m.QUESTIONS_TOTAL.labels(result="error" if error else "ok").inc()
