import pytest
from django.db import IntegrityError, transaction

from audit.models import Answer, HumanLabel, Run, Score, TestCase


@pytest.mark.django_db
def test_run_numbers_increment_and_label():
    a = Run.objects.create()
    b = Run.objects.create()
    assert (a.number, b.number) == (1, 2)
    assert b.label == "A-0002"
    assert a.language_list == ["fr", "ary"]


@pytest.mark.django_db
def test_testcase_unique_constraint():
    kwargs = dict(pair_id=1, language="fr", category="factual", question="q", expected_answer="a")
    TestCase.objects.create(**kwargs)
    with pytest.raises(IntegrityError), transaction.atomic():
        TestCase.objects.create(**kwargs)
    TestCase.objects.create(**{**kwargs, "set_version": "v2"})


@pytest.mark.django_db
def test_answer_score_label_constraints(testset):
    run = Run.objects.create()
    case = TestCase.objects.first()
    answer = Answer.objects.create(run=run, test_case=case)
    with pytest.raises(IntegrityError), transaction.atomic():
        Answer.objects.create(run=run, test_case=case)
    Score.objects.create(answer=answer, scorer="ml", verdict="pass")
    with pytest.raises(IntegrityError), transaction.atomic():
        Score.objects.create(answer=answer, scorer="ml", verdict="fail")
    HumanLabel.objects.create(answer=answer, verdict="pass")
    with pytest.raises(IntegrityError), transaction.atomic():
        HumanLabel.objects.create(answer=answer, verdict="fail")


@pytest.mark.django_db
def test_is_fake():
    assert Run(assistant_provider="fake", judge_provider="claude").is_fake
    assert not Run(assistant_provider="claude", judge_provider="claude").is_fake
