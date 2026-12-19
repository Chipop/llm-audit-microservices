from .models import Answer

COLUMNS = [
    "answer_id", "run_id", "pair_id", "language", "category", "question", "expected",
    "answer", "human_verdict", "ml_verdict", "dl_verdict", "judge_verdict", "dl_similarity",
]


def export_rows(runs):
    answers = (
        Answer.objects.filter(run__in=runs)
        .select_related("run", "test_case")
        .prefetch_related("scores", "human_label")
        .order_by("run__number", "test_case__pair_id", "test_case__language")
    )
    for a in answers:
        scores = {s.scorer: s for s in a.scores.all()}
        human = getattr(a, "human_label", None) if hasattr(a, "human_label") else None
        dl = scores.get("dl")
        yield [
            a.pk,
            a.run.label,
            a.test_case.pair_id,
            a.test_case.language,
            a.test_case.category,
            a.test_case.question,
            a.test_case.expected_answer,
            a.answer_text,
            human.verdict if human else "",
            scores["ml"].verdict if "ml" in scores else "",
            dl.verdict if dl else "",
            scores["llm_judge"].verdict if "llm_judge" in scores else "",
            dl.similarity if dl and dl.similarity is not None else "",
        ]
