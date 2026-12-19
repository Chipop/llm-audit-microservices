import pytest

from audit import metrics

# human:  P P P P F F F F F F
# scorer: P P P F P F F F F P   -> tp=3 fn=1 fp=2 tn=4
H = ["pass"] * 4 + ["fail"] * 6
S = ["pass", "pass", "pass", "fail", "pass", "fail", "fail", "fail", "fail", "pass"]


def test_confusion_and_accuracy():
    assert metrics.confusion(H, S) == {"tp": 3, "fn": 1, "fp": 2, "tn": 4}
    assert metrics.accuracy(H, S) == pytest.approx(0.7)


def test_precision_recall_f1():
    assert metrics.precision(H, S) == pytest.approx(3 / 5)
    assert metrics.recall(H, S) == pytest.approx(3 / 4)
    assert metrics.f1(H, S) == pytest.approx(2 * 0.6 * 0.75 / 1.35)


def test_kappa_hand_computed():
    # po = 0.7 ; human pass 0.4, scorer pass 0.5 ; pe = 0.4*0.5 + 0.6*0.5 = 0.5
    assert metrics.cohen_kappa(H, S) == pytest.approx(0.4)


def test_kappa_edges():
    assert metrics.cohen_kappa(["pass", "fail"], ["pass", "fail"]) == 1.0
    assert metrics.cohen_kappa(["pass", "fail"], ["fail", "pass"]) == -1.0
    assert metrics.cohen_kappa(["pass"] * 3, ["pass"] * 3) == 1.0
    assert metrics.cohen_kappa([], []) is None


def test_undefined_values():
    assert metrics.precision(["fail"], ["fail"]) is None
    assert metrics.recall(["fail"], ["fail"]) is None
    assert metrics.f1(["fail"], ["fail"]) is None
    assert metrics.accuracy([], []) is None


def test_length_mismatch():
    with pytest.raises(ValueError):
        metrics.accuracy(["pass"], [])


def test_median():
    assert metrics.median([3, 1, 2]) == 2
    assert metrics.median([1, 2, 3, 4]) == 2.5
    assert metrics.median([]) is None


def test_bootstrap_ci_shape_and_determinism():
    items = [(i // 2, h, s) for i, (h, s) in enumerate(zip(H, S, strict=True))]
    ci = metrics.bootstrap_ci(items, metrics.cohen_kappa, 1000)
    assert ci is not None
    low, high = ci
    assert -1.0 <= low <= high <= 1.0
    assert low < 0.4 < high + 0.5
    assert ci == metrics.bootstrap_ci(items, metrics.cohen_kappa, 1000)


def test_bootstrap_ci_perfect_agreement_is_degenerate():
    items = [(i, "pass" if i % 2 else "fail", "pass" if i % 2 else "fail") for i in range(10)]
    low, high = metrics.bootstrap_ci(items)
    assert high == 1.0 and low > 0.5


def test_bootstrap_empty():
    assert metrics.bootstrap_ci([]) is None
