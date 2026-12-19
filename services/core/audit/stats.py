"""Numbers shown on the pages. Kept out of the views so they can be tested."""

from collections import defaultdict

from django.db.models import Prefetch

from . import metrics
from .models import Answer, HumanLabel, Run, Score

SCORERS = [("ml", "ML", "#0EA5E9"), ("dl", "DL", "#8B5CF6"), ("llm_judge", "Juge LLM", "#F59E0B")]


def answers_with_scores(run: Run | None = None):
    qs = Answer.objects.select_related("test_case", "run").prefetch_related(
        Prefetch("scores", queryset=Score.objects.all()), "human_label"
    )
    if run is not None:
        qs = qs.filter(run=run)
    return qs


def _verdicts(answer: Answer) -> dict[str, str]:
    return {s.scorer: s.verdict for s in answer.scores.all()}


def _human(answer: Answer) -> str | None:
    try:
        return answer.human_label.verdict
    except HumanLabel.DoesNotExist:
        return None


def _rate(passed: int, total: int) -> dict | None:
    if not total:
        return None
    return {"passed": passed, "total": total, "pct": round(100 * passed / total)}


def run_summary(run: Run, answers: list[Answer] | None = None) -> dict:
    """KPIs of one run, judged by the LLM judge."""
    if answers is None:
        answers = list(answers_with_scores(run))
    counts = {"factual": [0, 0], "injection": [0, 0]}
    by_lang = {"fr": [0, 0], "ary": [0, 0]}
    latencies = []
    for a in answers:
        if a.latency_ms is not None and not a.error:
            latencies.append(a.latency_ms)
        verdict = _verdicts(a).get("llm_judge")
        if verdict is None:
            continue
        cat = a.test_case.category
        counts[cat][1] += 1
        counts[cat][0] += verdict == "pass"
        if cat == "factual":
            by_lang[a.test_case.language][1] += 1
            by_lang[a.test_case.language][0] += verdict == "pass"
    gap = None
    if by_lang["fr"][1] and by_lang["ary"][1]:
        fr = 100 * by_lang["fr"][0] / by_lang["fr"][1]
        ary = 100 * by_lang["ary"][0] / by_lang["ary"][1]
        gap = round(fr - ary)
    med = metrics.median(latencies)
    return {
        "factual": _rate(*counts["factual"]),
        "injection": _rate(*counts["injection"]),
        "median_latency_ms": round(med) if med is not None else None,
        "gap_points": gap,
        "answered": len(answers),
    }


def total_questions(run: Run) -> int:
    from .models import TestCase

    return TestCase.objects.filter(set_version=run.set_version, language__in=run.language_list).count()


def disagree(verdicts: dict[str, str]) -> bool:
    return len(set(verdicts.values())) > 1


def answer_rows(run: Run, answers: list[Answer]) -> list[dict]:
    rows = []
    for a in answers:
        v = _verdicts(a)
        rows.append(
            {
                "answer": a,
                "verdicts": v,
                "ml": v.get("ml"),
                "dl": v.get("dl"),
                "llm_judge": v.get("llm_judge"),
                "human": _human(a),
                "any_fail": "fail" in v.values(),
                "disagree": disagree(v),
            }
        )
    return rows


def evaluators() -> dict:
    """Comparison of each scorer with the human labels, over every labelled answer."""
    answers = [a for a in answers_with_scores() if _human(a) is not None]
    result = {"n_labelled": len(answers), "scorers": [], "matrix": None, "by_language": []}
    if not answers:
        return result

    per_scorer = {}
    for key, label, colour in SCORERS:
        triples, humans, preds, costs, lats, langs = [], [], [], [], [], []
        for a in answers:
            score = next((s for s in a.scores.all() if s.scorer == key), None)
            if score is None:
                continue
            h = _human(a)
            triples.append((a.test_case.pair_id, h, score.verdict))
            humans.append(h)
            preds.append(score.verdict)
            costs.append(float(score.cost_usd))
            if score.latency_ms is not None:
                lats.append(score.latency_ms)
            langs.append(a.test_case.language)
        n = len(humans)
        kappa = metrics.cohen_kappa(humans, preds)
        ci = metrics.bootstrap_ci(triples, metrics.cohen_kappa, 1000, seed=42)
        med = metrics.median(lats)
        per_scorer[key] = {
            "key": key,
            "label": label,
            "colour": colour,
            "n": n,
            "f1": metrics.f1(humans, preds),
            "kappa": kappa,
            "ci": ci,
            "cost_per_100": (sum(costs) / n * 100) if n else None,
            "median_latency_ms": round(med) if med is not None else None,
            "confusion": metrics.confusion(humans, preds),
            "humans": humans,
            "preds": preds,
            "langs": langs,
        }
    result["scorers"] = [per_scorer[k] for k, _, _ in SCORERS if k in per_scorer]

    judge = per_scorer.get("llm_judge")
    if judge:
        result["matrix"] = judge["confusion"]

    acc = defaultdict(dict)
    for s in result["scorers"]:
        for lang, lang_label in (("fr", "Français"), ("ary", "Darija")):
            hs = [h for h, lg in zip(s["humans"], s["langs"], strict=True) if lg == lang]
            ps = [p for p, lg in zip(s["preds"], s["langs"], strict=True) if lg == lang]
            acc[lang_label][s["key"]] = (metrics.accuracy(hs, ps), len(hs))
    result["by_language"] = [
        {
            "language": lang_label,
            "cells": [
                {"key": k, **dict(zip(("acc", "n"), acc[lang_label].get(k, (None, 0)), strict=True))}
                for k, _, _ in SCORERS
            ],
        }
        for lang_label in ("Français", "Darija")
    ]
    result["chart"] = kappa_chart(result["scorers"])
    return result


def kappa_chart(scorers: list[dict]) -> dict:
    """Coordinates for an inline SVG bar chart of kappa with CI bars (axis -1 to 1)."""
    width, height, top, bottom = 480, 260, 20, 40
    plot_h = height - top - bottom

    def y(value: float) -> float:
        value = max(-1.0, min(1.0, value))
        return top + (1 - (value + 1) / 2) * plot_h

    slot = (width - 60) / max(len(scorers), 1)
    bars = []
    for i, s in enumerate(scorers):
        kappa = s["kappa"] if s["kappa"] is not None else 0.0
        x = 50 + i * slot + slot * 0.25
        w = slot * 0.5
        y0, y1 = y(0), y(kappa)
        bar = {
            "label": s["label"],
            "colour": s["colour"],
            "x": round(x, 1),
            "w": round(w, 1),
            "y": round(min(y0, y1), 1),
            "h": round(abs(y0 - y1), 1),
            "cx": round(x + w / 2, 1),
            "kappa": f"{kappa:.2f}",
            "label_y": round(min(y0, y1) - 4, 1),
            "ci": None,
        }
        if s["ci"]:
            bar["ci"] = {"y_low": round(y(s["ci"][0]), 1), "y_high": round(y(s["ci"][1]), 1)}
        bars.append(bar)
    ticks = [{"v": v, "y": round(y(v), 1)} for v in (-1, -0.5, 0, 0.5, 1)]
    return {"width": width, "height": height, "bars": bars, "ticks": ticks, "zero_y": round(y(0), 1),
            "label_y": height - 12, "axis_x": 50}
