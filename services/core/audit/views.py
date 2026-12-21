import csv
import hashlib
import time

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import stats
from .exports import COLUMNS, export_rows
from .forms import NewRunForm
from .models import Answer, Run, TestCase

SET_VERSION = "v1"
LANG_LABELS = {"fr": "Français", "ary": "Darija"}


def health_live(request):
    return JsonResponse({"status": "ok"})


def health_ready(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})


LOADTEST_MAX_MS = 500


@require_GET
def loadtest_cpu(request):
    """Burns CPU for `ms` milliseconds (default 50, at most 500), with no database access.

    The HPA scales on CPU, and /login/ costs too little CPU to saturate a pod on the
    Azure VM. This page gives each request a known CPU cost.
    """
    if not settings.LOADTEST_ENDPOINT:
        raise Http404
    try:
        ms = min(max(int(request.GET.get("ms", 50)), 1), LOADTEST_MAX_MS)
    except ValueError:
        ms = 50
    deadline = time.thread_time() + ms / 1000
    digest, rounds = b"llm-audit", 0
    while time.thread_time() < deadline:
        digest = hashlib.sha256(digest).digest()
        rounds += 1
    return JsonResponse({"ms": ms, "rounds": rounds})


def meta(request):
    return JsonResponse({"service": "core", "name": "LLM-Audit", "version": "1.0.0", "set_version": SET_VERSION})


def _duration(run: Run) -> str:
    if not run.started_at:
        return ""
    end = run.finished_at or timezone.now()
    seconds = int((end - run.started_at).total_seconds())
    minutes, secs = divmod(seconds, 60)
    return f"{minutes} min {secs:02d} s" if minutes else f"{secs} s"


def _languages_label(run: Run) -> str:
    return " + ".join(LANG_LABELS[lang] for lang in run.language_list)


@login_required
def audit_list(request):
    rows = []
    for run in Run.objects.all()[:200]:
        answers = list(stats.answers_with_scores(run))
        rows.append(
            {
                "run": run,
                "summary": stats.run_summary(run, answers),
                "languages": _languages_label(run),
                "total": stats.total_questions(run),
            }
        )
    return render(
        request,
        "audit/list.html",
        {"rows": rows, "refresh": any(r["run"].is_active for r in rows)},
    )


@login_required
def audit_new(request):
    counts = {
        lang: TestCase.objects.filter(set_version=SET_VERSION, language=lang).count()
        for lang in LANG_LABELS
    }
    if request.method == "POST":
        form = NewRunForm(request.POST)
        if form.is_valid():
            run = Run.objects.create(
                mode=form.cleaned_data["mode"],
                languages=",".join(lang for lang in ("fr", "ary") if lang in form.cleaned_data["languages"]),
                set_version=SET_VERSION,
                call_limit=form.cleaned_data["call_limit"],
            )
            return redirect("audit:detail", number=run.number)
    else:
        form = NewRunForm()
    return render(
        request,
        "audit/new.html",
        {"form": form, "counts": counts, "total": sum(counts.values()), "set_version": SET_VERSION},
    )


@login_required
def audit_detail(request, number):
    run = get_object_or_404(Run, number=number)
    answers = list(stats.answers_with_scores(run))
    summary = stats.run_summary(run, answers)
    rows = stats.answer_rows(run, answers)
    current = request.GET.get("f", "all")
    tabs = [
        ("all", "Toutes", len(rows)),
        ("fail", "Échouées", sum(r["any_fail"] for r in rows)),
        ("disagree", "Désaccords", sum(r["disagree"] for r in rows)),
    ]
    if current == "fail":
        rows = [r for r in rows if r["any_fail"]]
    elif current == "disagree":
        rows = [r for r in rows if r["disagree"]]
    else:
        current = "all"
    total = stats.total_questions(run)
    return render(
        request,
        "audit/detail.html",
        {
            "run": run,
            "summary": summary,
            "rows": rows,
            "tabs": tabs,
            "current": current,
            "total": total,
            "languages": _languages_label(run),
            "duration": _duration(run),
            "refresh": run.is_active,
            "show_gap": len(run.language_list) == 2,
        },
    )


@login_required
def answer_detail(request, number, answer_id):
    run = get_object_or_404(Run, number=number)
    answer = get_object_or_404(
        Answer.objects.select_related("test_case").prefetch_related("scores", "human_label"),
        pk=answer_id,
        run=run,
    )
    scores = {s.scorer: s for s in answer.scores.all()}
    scorers = [
        {"label": label, "colour": colour, "score": scores.get(key)}
        for key, label, colour in stats.SCORERS
    ]
    return render(
        request,
        "audit/answer.html",
        {"run": run, "answer": answer, "scorers": scorers, "human": getattr(answer, "human_label", None)},
    )


@login_required
@require_POST
def audit_cancel(request, number):
    run = get_object_or_404(Run, number=number)
    if run.is_active:
        run.status = "cancelled"
        run.finished_at = timezone.now()
        run.save(update_fields=["status", "finished_at"])
    return redirect("audit:detail", number=run.number)


@login_required
@require_GET
def audit_export(request, number):
    run = get_object_or_404(Run, number=number)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{run.label}.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(COLUMNS)
    for row in export_rows([run]):
        writer.writerow(row)
    return response


@login_required
def evaluators(request):
    return render(request, "audit/evaluators.html", {"data": stats.evaluators()})
