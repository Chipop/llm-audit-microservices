"""Send a steady request rate to the load endpoint and report each step.

Runs inside the cluster (scripts/load-test.sh starts it as a Job), so requests go
through the core-web Service and are spread over every core-web pod.

  python manage.py load_test --url http://core-web:8000/api/v1/load --rps 20,40,80 --step-seconds 60
"""

import http.client
import os
import queue
import threading
import time
from collections import Counter
from urllib.parse import urlsplit

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Envoie un débit fixe de requêtes à /api/v1/load, par paliers, et affiche les résultats."

    def add_arguments(self, parser):
        parser.add_argument("--url", default="http://core-web:8000/api/v1/load")
        parser.add_argument("--rps", default="20,40,60,80,120", help="Débits successifs, séparés par des virgules.")
        parser.add_argument("--step-seconds", type=int, default=60)
        parser.add_argument("--threads", type=int, default=64)
        parser.add_argument("--report-seconds", type=int, default=10)
        parser.add_argument("--timeout", type=float, default=10.0)

    def handle(self, *args, **opts):
        token = os.environ.get("LOAD_TEST_TOKEN", "")
        if not token:
            raise CommandError("LOAD_TEST_TOKEN est obligatoire.")
        try:
            rates = [float(r) for r in opts["rps"].split(",") if r.strip()]
        except ValueError as exc:
            raise CommandError("--rps attend des nombres séparés par des virgules.") from exc
        if not rates or min(rates) <= 0:
            raise CommandError("--rps attend des débits positifs.")
        url = urlsplit(opts["url"])
        if url.scheme not in ("http", "https") or not url.hostname:
            raise CommandError("--url doit être une URL http(s).")
        path = url.path + (f"?{url.query}" if url.query else "")
        conn_class = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
        port = url.port or (443 if url.scheme == "https" else 80)

        tickets: queue.Queue = queue.Queue()
        lock = threading.Lock()
        window = {"status": Counter(), "latencies": [], "pods": set()}
        stop = threading.Event()

        def worker():
            conn = None
            while not stop.is_set():
                try:
                    tickets.get(timeout=0.5)
                except queue.Empty:
                    continue
                start = time.monotonic()
                try:
                    if conn is None:
                        conn = conn_class(url.hostname, port, timeout=opts["timeout"])
                    conn.request("GET", path, headers={"X-Load-Token": token})
                    response = conn.getresponse()
                    body = response.read()
                    status = str(response.status)
                    pod = None
                    if response.status == 200:
                        pod = body.split(b'"pod": "', 1)[-1].split(b'"', 1)[0].decode(errors="replace")
                except (OSError, http.client.HTTPException):
                    status, pod = "error", None
                    if conn is not None:
                        conn.close()
                    conn = None
                elapsed = time.monotonic() - start
                with lock:
                    window["status"][status] += 1
                    window["latencies"].append(elapsed)
                    if pod:
                        window["pods"].add(pod)

        threads = [threading.Thread(target=worker, daemon=True) for _ in range(opts["threads"])]
        for thread in threads:
            thread.start()

        self.stdout.write(f"Cible {opts['url']}, paliers {rates} req/s de {opts['step_seconds']} s chacun.")
        self.stdout.write("temps  cible  envoyé/s  ok/s  autres  p50 ms  p95 ms  pods")
        t0 = last_report = time.monotonic()
        for rate in rates:
            step_end = time.monotonic() + opts["step_seconds"]
            interval = 1.0 / rate
            next_send = time.monotonic()
            while time.monotonic() < step_end:
                now = time.monotonic()
                while next_send <= now:
                    tickets.put(1)
                    next_send += interval
                if now - last_report >= opts["report_seconds"]:
                    self._report(window, lock, now - t0, rate, now - last_report)
                    last_report = now
                time.sleep(min(0.01, max(0.0, next_send - time.monotonic())))
            # Close the step: each report then covers a single rate.
            now = time.monotonic()
            if now - last_report >= 0.5:
                self._report(window, lock, now - t0, rate, now - last_report)
            last_report = now
        stop.set()
        self.stdout.write("Fin du test.")

    def _report(self, window, lock, at, rate, seconds):
        with lock:
            status, latencies, pods = window["status"], sorted(window["latencies"]), window["pods"]
            window["status"], window["latencies"], window["pods"] = Counter(), [], set()
        done = sum(status.values())
        ok = status.get("200", 0)
        p50 = latencies[len(latencies) // 2] * 1000 if latencies else 0
        p95 = latencies[int(len(latencies) * 0.95)] * 1000 if latencies else 0
        self.stdout.write(
            f"{at:5.0f}s {rate:6.0f} {done / seconds:9.1f} {ok / seconds:5.1f} {done - ok:7d} {p50:7.0f} {p95:7.0f}  {len(pods)}"
        )
