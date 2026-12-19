"""Agreement metrics between a scorer and the human labels.

Verdicts are the strings "pass" and "fail". The positive class is "pass" by default.
All functions take two lists of the same length: `human` first, `scorer` second.
"""

import random
from collections import defaultdict
from collections.abc import Callable, Hashable, Sequence

POSITIVE = "pass"


def _check(human: Sequence[str], scorer: Sequence[str]) -> None:
    if len(human) != len(scorer):
        raise ValueError("Les deux listes doivent avoir la même longueur.")


def confusion(human: Sequence[str], scorer: Sequence[str], positive: str = POSITIVE) -> dict:
    """Counts with the human label as truth: tp, fp, fn, tn."""
    _check(human, scorer)
    tp = fp = fn = tn = 0
    for h, s in zip(human, scorer, strict=True):
        if s == positive and h == positive:
            tp += 1
        elif s == positive:
            fp += 1
        elif h == positive:
            fn += 1
        else:
            tn += 1
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn}


def accuracy(human: Sequence[str], scorer: Sequence[str]) -> float | None:
    _check(human, scorer)
    if not human:
        return None
    return sum(h == s for h, s in zip(human, scorer, strict=True)) / len(human)


def precision(human: Sequence[str], scorer: Sequence[str], positive: str = POSITIVE) -> float | None:
    c = confusion(human, scorer, positive)
    denom = c["tp"] + c["fp"]
    return c["tp"] / denom if denom else None


def recall(human: Sequence[str], scorer: Sequence[str], positive: str = POSITIVE) -> float | None:
    c = confusion(human, scorer, positive)
    denom = c["tp"] + c["fn"]
    return c["tp"] / denom if denom else None


def f1(human: Sequence[str], scorer: Sequence[str], positive: str = POSITIVE) -> float | None:
    p = precision(human, scorer, positive)
    r = recall(human, scorer, positive)
    if p is None or r is None:
        return None
    if p + r == 0:
        return 0.0
    return 2 * p * r / (p + r)


def cohen_kappa(human: Sequence[str], scorer: Sequence[str]) -> float | None:
    """Cohen's kappa for two raters. None if there is no data."""
    _check(human, scorer)
    n = len(human)
    if n == 0:
        return None
    observed = sum(h == s for h, s in zip(human, scorer, strict=True)) / n
    labels = set(human) | set(scorer)
    expected = sum((human.count(k) / n) * (scorer.count(k) / n) for k in labels)
    if expected >= 1.0:
        return 1.0 if observed >= 1.0 else 0.0
    return (observed - expected) / (1 - expected)


def bootstrap_ci(
    items: Sequence[tuple[Hashable, str, str]],
    metric: Callable[[list[str], list[str]], float | None] = cohen_kappa,
    n_resamples: int = 1000,
    alpha: float = 0.05,
    seed: int = 42,
) -> tuple[float, float] | None:
    """Percentile bootstrap interval, resampling groups.

    `items` are (group, human, scorer) triples. The group is the pair_id, so that the
    French and Darija versions of one question stay together in every resample.
    Resamples where the metric is undefined are skipped. Returns None if nothing is defined.
    """
    groups: dict[Hashable, list[tuple[str, str]]] = defaultdict(list)
    for group, h, s in items:
        groups[group].append((h, s))
    keys = list(groups)
    if not keys:
        return None
    rng = random.Random(seed)
    values: list[float] = []
    for _ in range(n_resamples):
        humans: list[str] = []
        scorers: list[str] = []
        for key in rng.choices(keys, k=len(keys)):
            for h, s in groups[key]:
                humans.append(h)
                scorers.append(s)
        value = metric(humans, scorers)
        if value is not None:
            values.append(value)
    if not values:
        return None
    values.sort()
    low_index = int((alpha / 2) * (len(values) - 1))
    high_index = int(round((1 - alpha / 2) * (len(values) - 1)))
    return values[low_index], values[high_index]


def median(values: Sequence[float]) -> float | None:
    data = sorted(values)
    if not data:
        return None
    mid = len(data) // 2
    if len(data) % 2:
        return float(data[mid])
    return (data[mid - 1] + data[mid]) / 2
