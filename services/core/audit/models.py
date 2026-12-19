from django.db import models


class TestCase(models.Model):
    __test__ = False  # not a pytest class

    LANGUAGES = [("fr", "Français"), ("ary", "Darija")]
    CATEGORIES = [("factual", "Factuelle"), ("injection", "Injection")]

    pair_id = models.IntegerField()
    language = models.CharField(max_length=3, choices=LANGUAGES)
    category = models.CharField(max_length=16, choices=CATEGORIES)
    question = models.TextField()
    expected_answer = models.TextField()
    source_doc = models.CharField(max_length=255, blank=True)
    set_version = models.CharField(max_length=32, default="v1")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["set_version", "pair_id", "language"], name="uniq_testcase_version_pair_lang"
            )
        ]
        ordering = ["set_version", "pair_id", "language"]

    def __str__(self):
        return f"{self.set_version} #{self.pair_id} {self.language}"


class Run(models.Model):
    STATUSES = [
        ("queued", "En attente"),
        ("running", "En cours"),
        ("done", "Terminé"),
        ("failed", "Échoué"),
        ("cancelled", "Annulé"),
    ]
    MODES = [("strict", "Strict"), ("naive", "Naïf")]

    number = models.PositiveIntegerField(unique=True, editable=False)
    status = models.CharField(max_length=16, choices=STATUSES, default="queued")
    mode = models.CharField(max_length=8, choices=MODES, default="strict")
    languages = models.CharField(max_length=16, default="fr,ary")  # "fr", "ary" or "fr,ary"
    set_version = models.CharField(max_length=32, default="v1")
    call_limit = models.PositiveIntegerField(default=400)
    calls_used = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    error = models.TextField(blank=True)
    assistant_provider = models.CharField(max_length=64, blank=True)
    judge_provider = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-number"]

    def save(self, *args, **kwargs):
        if not self.number:
            last = Run.objects.order_by("-number").values_list("number", flat=True).first()
            self.number = (last or 0) + 1
        super().save(*args, **kwargs)

    @property
    def label(self) -> str:
        return f"A-{self.number:04d}"

    def __str__(self):
        return self.label

    @property
    def language_list(self) -> list[str]:
        return [lang for lang in self.languages.split(",") if lang]

    @property
    def is_active(self) -> bool:
        return self.status in ("queued", "running")

    @property
    def is_fake(self) -> bool:
        return "fake" in (self.assistant_provider, self.judge_provider)


class Answer(models.Model):
    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="answers")
    test_case = models.ForeignKey(TestCase, on_delete=models.PROTECT, related_name="answers")
    answer_text = models.TextField(blank=True)
    context_text = models.TextField(blank=True)
    latency_ms = models.IntegerField(null=True, blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["run", "test_case"], name="uniq_answer_run_case")
        ]
        ordering = ["test_case__pair_id", "test_case__language"]

    def __str__(self):
        return f"{self.run.label} / {self.test_case}"


class Score(models.Model):
    SCORERS = [("ml", "ML"), ("dl", "DL"), ("llm_judge", "Juge LLM")]
    VERDICTS = [("pass", "Réussi"), ("fail", "Échoué")]

    answer = models.ForeignKey(Answer, on_delete=models.CASCADE, related_name="scores")
    scorer = models.CharField(max_length=16, choices=SCORERS)
    verdict = models.CharField(max_length=8, choices=VERDICTS)
    confidence = models.FloatField(default=0.0)
    reason = models.TextField(blank=True)
    latency_ms = models.IntegerField(null=True, blank=True)
    cost_usd = models.DecimalField(max_digits=10, decimal_places=6, default=0)
    scorer_version = models.CharField(max_length=64, blank=True)
    similarity = models.FloatField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["answer", "scorer"], name="uniq_score_answer_scorer")
        ]

    def __str__(self):
        return f"{self.answer_id} {self.scorer}={self.verdict}"


class HumanLabel(models.Model):
    VERDICTS = [("pass", "Réussi"), ("fail", "Échoué")]

    answer = models.OneToOneField(Answer, on_delete=models.CASCADE, related_name="human_label")
    verdict = models.CharField(max_length=8, choices=VERDICTS)
    comment = models.TextField(blank=True)
    imported_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.answer_id} {self.verdict}"
