from prometheus_client import Counter, Histogram

REQUESTS = Counter("scoring_requests_total", "Notations demandées", ["scorer"])
SECONDS = Histogram(
    "scoring_seconds",
    "Durée d'une notation",
    ["scorer"],
    buckets=(0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
ERRORS = Counter("scoring_errors_total", "Notations en erreur", ["scorer"])
JUDGE_TOKENS = Counter("judge_tokens_total", "Jetons utilisés par le juge", ["kind"])

# Create every series at 0, so dashboards and alerts show 0 instead of "no data".
for _name in ("ml", "dl", "llm_judge"):
    REQUESTS.labels(_name)
    ERRORS.labels(_name)
for _kind in ("input", "output"):
    JUDGE_TOKENS.labels(_kind)
