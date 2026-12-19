from prometheus_client import Counter, Gauge, Histogram

RUNS_TOTAL = Counter("audit_runs_total", "Audit runs finished", ["status"])
RUN_SECONDS = Histogram(
    "audit_run_seconds", "Duration of an audit run", buckets=(5, 15, 30, 60, 120, 300, 600, 1800)
)
QUESTIONS_TOTAL = Counter("audit_questions_total", "Questions processed", ["result"])
QUEUE_LENGTH = Gauge("audit_queue_length", "Runs waiting in the queue")
ASSISTANT_SECONDS = Histogram("assistant_call_seconds", "Duration of assistant calls")
SCORING_SECONDS = Histogram("scoring_call_seconds", "Duration of scoring calls")
