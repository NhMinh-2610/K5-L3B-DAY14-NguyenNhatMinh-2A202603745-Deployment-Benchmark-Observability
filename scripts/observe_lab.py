"""Collect real Prometheus/Jaeger/Locust evidence for CP8.

Run under WSL: python scripts/observe_lab.py up|A|B|C|D|E|traces|scale|diagnostics|down
Only the k5-day14-observability Compose project is managed by this script.
"""
import json
import base64
import csv
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "06-lab-complete/benchmark-observability/production"
OUT = ROOT / "reports/observability"
OUT.mkdir(parents=True, exist_ok=True)
COMPOSE = ["docker", "compose", "-p", "k5-day14-observability"]
BASELINE = {"AGENT_VERSION": "v2", "LLM_MODEL": "mock-llm-small",
            "MOCK_ERROR_RATE": "0.01", "MOCK_SLOW_RATE": "0.03"}
KEY = "day14-lab-key"  # Public demonstration key already supplied by the lab.


def run(arguments, name, environment=None, timeout=1200, allow_failure=False):
    print("Running:", " ".join(arguments), flush=True)
    with (OUT / f"{name}.txt").open("w") as log:
        result = subprocess.run(arguments, cwd=DIRECTORY, env={**os.environ, **(environment or {})},
                                stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
    if result.returncode and not allow_failure:
        raise RuntimeError((OUT / f"{name}.txt").read_text()[-2500:])
    return result.returncode


def get(url):
    with urllib.request.urlopen(url, timeout=20) as response:
        return json.loads(response.read())


def save(name, data):
    (OUT / f"{name}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False))


def up():
    (DIRECTORY / "benchmark-results").mkdir(exist_ok=True)
    run([*COMPOSE, "up", "-d", "--build", "--scale", "agent=2"], "stack-up", BASELINE)
    # The readiness endpoint returns plain text, so poll the JSON APIs instead.
    for _ in range(120):
        try:
            get("http://127.0.0.1:8080/health")
            get("http://127.0.0.1:9090/api/v1/targets")
            get("http://127.0.0.1:16686/api/v3/services")
            break
        except (OSError, ValueError):
            time.sleep(2)
    else:
        raise TimeoutError("Stack API startup timeout")
    run(["docker", "run", "--rm", "-v", f"{DIRECTORY}/prometheus:/p:ro",
         "--entrypoint", "promtool", "prom/prometheus:v3.16.0", "test", "rules",
         "/p/alert_rules_test.yml"], "alert-rule-tests")
    run([*COMPOSE, "run", "--no-deps", "-d", "--rm", "--name", "k5-day14-observability-load", "locust",
         "-f", "/mnt/locust/locustfile.py", "--host", "http://nginx", "--headless",
         "-u", "30", "-r", "5", "-t", "30m"], "background-load")
    print("Stack ready: Grafana 3000, Prometheus 9090, Jaeger 16686", flush=True)


def metrics(name):
    queries = {
        "rps_by_instance": 'sum by (instance) (rate(http_requests_total{job="agent",route="/ask"}[1m]))',
        "p95_seconds": 'histogram_quantile(0.95,sum by (le)(rate(http_request_duration_seconds_bucket{job="agent",route="/ask"}[1m])))',
        "avg_seconds": 'sum(rate(http_request_duration_seconds_sum{job="agent",route="/ask"}[1m]))/sum(rate(http_request_duration_seconds_count{job="agent",route="/ask"}[1m]))',
        "tokens_by_type": 'sum by (type)(rate(llm_tokens_total{job="agent"}[1m]))',
        "error_rate": 'sum(rate(http_requests_total{job="agent",route="/ask",status=~"5.."}[1m]))/sum(rate(http_requests_total{job="agent",route="/ask"}[1m]))',
        "cost_usd_per_hour": 'sum(rate(llm_cost_usd_total{job="agent"}[5m]))*3600',
    }
    data = {key: get("http://127.0.0.1:9090/api/v1/query?" + urllib.parse.urlencode({"query": query}))
            for key, query in queries.items()}
    data["recorded_at"] = datetime.now(timezone.utc).isoformat()
    save(f"{name}-metrics", data)


def wait_alerts(name, required, started, limit=240):
    timeline, previous = [], None
    while time.monotonic() - started < limit:
        response = get("http://127.0.0.1:9090/api/v1/alerts")
        states = [{"name": a["labels"]["alertname"], "state": a["state"],
                   "activeAt": a.get("activeAt"), "value": a.get("value")}
                  for a in response["data"]["alerts"]]
        firing = sorted({a["name"] for a in states if a["state"] == "firing"})
        elapsed = round(time.monotonic() - started, 2)
        timeline.append({"elapsed_seconds": elapsed, "alerts": states})
        signature = [(a["name"], a["state"]) for a in states]
        if signature != previous:
            print(name, elapsed, "seconds:", signature, flush=True)
            previous = signature
        save(f"{name}-timeline", timeline)
        if set(required).issubset(firing):
            save(f"{name}-result", {"required": required, "firing": firing,
                                    "elapsed_seconds": elapsed, "observed": True})
            metrics(name)
            return
        time.sleep(5)
    save(f"{name}-result", {"required": required, "elapsed_seconds": elapsed, "observed": False})
    metrics(name)
    raise RuntimeError(f"{name}: expected alerts not observed; retain evidence without inventing a pass")


def experiment(name):
    environment = dict(BASELINE)
    if name == "A":
        environment["MOCK_ERROR_RATE"] = "0.2"
        required = ["AgentHighErrorRate"]
    elif name == "B":
        # Retain A's error injection so both alerts can be captured together.
        environment.update(MOCK_ERROR_RATE="0.2", MOCK_SLOW_RATE="0.3")
        required = ["AgentHighErrorRate", "AgentHighLatencyP95"]
    elif name == "C":
        environment["LLM_MODEL"] = "mock-llm-large"
        required = ["LLMCostBurnRateHigh"]
    else:
        required = ["AgentInstanceDown"]
    started = time.monotonic()
    run([*COMPOSE, "up", "-d", "--no-deps", "--force-recreate", "--scale", "agent=2", "agent"],
        f"{name}-configure", environment)
    if name != "B":
        run([*COMPOSE, "up", "-d", "--no-deps", "--force-recreate", "--renew-anon-volumes", "prometheus"], f"{name}-reset-prometheus")
        time.sleep(15)
    paused = None
    if name == "D":
        paused = subprocess.check_output([*COMPOSE, "ps", "-q", "agent"], cwd=DIRECTORY, text=True).split()[0]
        run(["docker", "pause", paused], "D-pause")
        started = time.monotonic()
    try:
        wait_alerts(name, required, started)
    finally:
        if paused:
            run(["docker", "unpause", paused], "D-unpause")


def quality_failure():
    environment = {**BASELINE, "AGENT_VERSION": "v1"}
    run([*COMPOSE, "up", "-d", "--no-deps", "--force-recreate", "--scale", "agent=2", "agent"],
        "E-configure", environment)
    run([*COMPOSE, "up", "-d", "--no-deps", "--force-recreate", "--renew-anon-volumes", "prometheus"], "E-reset-prometheus")
    time.sleep(15)
    run([sys.executable, str(ROOT / "06-lab-complete/benchmark-observability/develop/eval/run_eval.py"),
         "--url", "http://127.0.0.1:8080", "--api-key", KEY, "--min-accuracy", "0.85",
         "--out", str(ROOT / "reports/eval_production_v1.json")], "E-eval", allow_failure=True)
    started = time.monotonic()
    timeline = []
    for _ in range(30):
        timeline.append({"elapsed_seconds": round(time.monotonic() - started, 2),
                         "response": get("http://127.0.0.1:9090/api/v1/alerts")})
        time.sleep(5)
    save("E-timeline", timeline)
    metrics("E")


def find_traces(minimum_duration=None):
    """Jaeger 2.23 exposes OTLP JSON through API v3, not the old /api/traces."""
    now = datetime.now(timezone.utc)
    query = {
        "query.service_name": "observable-agent", "query.search_depth": "100",
        "query.start_time_min": (now - timedelta(minutes=30)).isoformat(),
        "query.start_time_max": now.isoformat(),
    }
    if minimum_duration:
        query["query.duration_min"] = minimum_duration
    with urllib.request.urlopen("http://127.0.0.1:16686/api/v3/traces?" + urllib.parse.urlencode(query), timeout=30) as response:
        payload = response.read().decode()
    messages = [json.loads(line) for line in payload.splitlines() if line.strip()]
    save("trace-search-slow-otlp" if minimum_duration else "trace-search-otlp", messages)
    normalized = {}
    def identifier(text, size):
        if len(text) == size and all(c in "0123456789abcdefABCDEF" for c in text):
            return text.lower()
        return base64.b64decode(text).hex()
    for message in messages:
        if "error" in message:
            raise RuntimeError(message["error"])
        for resource in message.get("result", {}).get("resourceSpans", []):
            for scope in resource.get("scopeSpans", []):
                for span in scope.get("spans", []):
                    trace_id = identifier(span["traceId"], 32)
                    trace = normalized.setdefault(trace_id, {"traceID": trace_id, "spans": [], "source": "Jaeger API v3 OTLP"})
                    trace["spans"].append({
                        "spanID": identifier(span["spanId"], 16), "operationName": span["name"],
                        "duration": (int(span["endTimeUnixNano"]) - int(span["startTimeUnixNano"])) / 1000,
                        "error": span.get("status", {}).get("code") in (2, "STATUS_CODE_ERROR"),
                        "events": span.get("events", []),
                    })
    return list(normalized.values())


def traces():
    logs = subprocess.check_output([*COMPOSE, "logs", "--no-color", "--no-log-prefix", "agent"],
                                   cwd=DIRECTORY, text=True)
    # Recreating agents removes their old container logs. Select traces whose
    # current logs can actually be retained as evidence, not stale traces.
    slow = [trace for trace in find_traces("1s") if trace["traceID"] in logs]
    errors = [trace for trace in find_traces() if trace["traceID"] in logs
              and any(span["error"] for span in trace["spans"])]
    if not slow or not errors:
        raise RuntimeError("Need a real slow trace and error trace before making screenshots")
    chosen = max(slow, key=lambda trace: max(span["duration"] for span in trace["spans"]))
    failure = errors[0]
    save("slow-trace", chosen)
    save("error-trace", failure)
    lines = [line for line in logs.splitlines() if chosen["traceID"] in line or failure["traceID"] in line]
    (OUT / "trace-matched-logs.jsonl").write_text("\n".join(lines) + "\n")
    if not any(chosen["traceID"] in line for line in lines):
        raise RuntimeError("Slow trace has no corresponding application log")
    save("capture-urls", {
        "grafana": "http://localhost:3000/d/day14-agent-overview/day-14-ai-agent-overview?orgId=1&from=now-5m&to=now&refresh=5s",
        "slow_trace": "http://localhost:16686/trace/" + chosen["traceID"],
        "error_trace": "http://localhost:16686/trace/" + failure["traceID"],
        "alerts": "http://localhost:9090/alerts"})
    print("Trace IDs:", chosen["traceID"], failure["traceID"], flush=True)


def validate_scale_csv(replicas):
    with (DIRECTORY / f"benchmark-results/scale_{replicas}_stats.csv").open() as handle:
        row = next(row for row in csv.DictReader(handle) if row["Name"] == "Aggregated")
    log = (OUT / f"scale-{replicas}-locust.txt").read_text()
    counts = re.findall(r"^\s+Aggregated\s+(\d+)\s+(\d+)\(", log, re.MULTILINE)
    assert counts
    final_requests, final_failures = map(int, counts[-1])
    requests, failures = int(row["Request Count"]), int(row["Failure Count"])
    # Locust writes periodic CSV snapshots; requests drained during shutdown
    # can appear only in the final console. Reject stale/partial CSV exports.
    duration = requests / float(row["Requests/s"])
    assert "Run time limit set to 120 seconds" in log and 115 <= duration <= 140
    assert 0.98 * final_requests <= requests <= final_requests and failures <= final_failures
    return {"csv_near_final_console": True, "measured_seconds": duration,
            "csv_requests": requests, "csv_failures": failures,
            "final_console_requests": final_requests, "final_console_failures": final_failures,
            "csv_console_request_delta": final_requests - requests}


def scaling(replica_counts=(1, 3)):
    # End the 30-user chaos load so both scale measurements have only 100 users.
    subprocess.run(["docker", "rm", "-f", "k5-day14-observability-load"], check=False, stdout=subprocess.DEVNULL)
    for replicas in replica_counts:
        run([*COMPOSE, "up", "-d", "--no-deps", "--force-recreate", "--scale", f"agent={replicas}",
             "--wait", "--wait-timeout", "90", "agent"],
            f"scale-{replicas}-configure", BASELINE)
        time.sleep(15)
        def instances():
            ids = subprocess.check_output([*COMPOSE, "ps", "-q", "agent"], cwd=DIRECTORY, text=True).split()
            states = json.loads(subprocess.check_output(["docker", "inspect", *ids], text=True))
            assert len(states) == replicas and all(item["State"]["Running"] and
                item["State"].get("Health", {}).get("Status") == "healthy" for item in states)
            return [{"name": item["Name"], "id": item["Id"], "health": item["State"]["Health"]["Status"]}
                    for item in states]
        before = instances()
        save(f"scale-{replicas}-instances-before", before)
        # Compose run otherwise reconciles dependencies to deploy.replicas=2,
        # silently invalidating the requested 1-versus-3 measurement.
        # Write inside Docker's Linux filesystem, then copy after Locust exits.
        # A live Windows/OneDrive bind left one stats.csv at an interim snapshot.
        container = f"k5-day14-benchmark-{replicas}"
        volume = f"k5-day14-benchmark-{replicas}-results"
        run(["docker", "volume", "create", volume], f"scale-{replicas}-volume")
        uid = subprocess.check_output(["docker", "run", "--rm", "--entrypoint", "id",
                                       "locustio/locust:2.47.0", "-u"], text=True).strip()
        run(["docker", "run", "--rm", "--user", "0", "-v", f"{volume}:/mnt/results",
             "--entrypoint", "chown", "locustio/locust:2.47.0", f"{uid}:{uid}", "/mnt/results"],
            f"scale-{replicas}-permissions")
        run([*COMPOSE, "run", "--no-deps", "--name", container,
             "-v", f"{volume}:/mnt/results", "locust", "-f", "/mnt/locust/locustfile.py", "--host", "http://nginx",
             "--headless", "-u", "100", "-r", "10", "-t", "2m", "--csv", f"/mnt/results/scale_{replicas}"],
            f"scale-{replicas}-locust", BASELINE, allow_failure=True)
        state = json.loads(subprocess.check_output(["docker", "inspect", container], text=True))[0]
        mount = next(item for item in state["Mounts"] if item["Destination"] == "/mnt/results")
        assert mount["Type"] == "volume" and mount["Name"] == volume
        run(["docker", "cp", f"{container}:/mnt/results/.", str(DIRECTORY / "benchmark-results")],
            f"scale-{replicas}-copy")
        after = instances()
        assert {item["id"] for item in before} == {item["id"] for item in after}
        save(f"scale-{replicas}-instances", {"expected": replicas, "before": before, "after": after,
             **validate_scale_csv(replicas),
             "result_mount_type": mount["Type"], "locust_exit_code": state["State"]["ExitCode"]})
        run(["docker", "rm", container], f"scale-{replicas}-remove")
        run(["docker", "volume", "rm", volume], f"scale-{replicas}-remove-volume")
    metrics("scaling")


def diagnostics():
    """Retain gateway failures within each final Locust run's UTC interval."""
    for replicas in (1, 3):
        log = (OUT / f"scale-{replicas}-locust.txt").read_text()
        stamps = re.findall(r"\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+\]", log)
        start = datetime.strptime(stamps[0], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        end = datetime.strptime(stamps[-1], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc) + timedelta(seconds=1)
        output = subprocess.check_output([*COMPOSE, "logs", "--no-color", "--since", start.isoformat(),
                                          "--until", end.isoformat(), "nginx"], cwd=DIRECTORY, text=True)
        errors = [line for line in output.splitlines() if "[error]" in line]
        save(f"scale-{replicas}-gateway", {"start_utc": start.isoformat(), "end_utc": end.isoformat(),
            "counts": {phrase: sum(phrase in line for line in errors) for phrase in
                       ("upstream timed out", "connect() failed", "no live upstreams", "upstream prematurely closed")},
            "first_error_samples": errors[:8]})
    ids = subprocess.check_output([*COMPOSE, "ps", "-q", "agent"], cwd=DIRECTORY, text=True).split()
    states = json.loads(subprocess.check_output(["docker", "inspect", *ids], text=True))
    resources = []
    for state in states:
        cpu = subprocess.check_output(["docker", "exec", state["Id"], "cat", "/sys/fs/cgroup/cpu.stat"], text=True)
        resources.append({"name": state["Name"], "running": state["State"]["Running"],
                          "oom_killed": state["State"]["OOMKilled"], "restart_count": state["RestartCount"],
                          "cpu_limit": state["HostConfig"]["NanoCpus"] / 1e9,
                          "memory_limit_bytes": state["HostConfig"]["Memory"],
                          "cpu_stat_since_creation": dict(line.split() for line in cpu.splitlines())})
    save("scale-final-resources", resources)
    try:
        urllib.request.urlopen("http://127.0.0.1:8080/metrics", timeout=10)
    except urllib.error.HTTPError as error:
        save("gateway-metrics", {"url": "http://127.0.0.1:8080/metrics", "status": error.code})


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode in {"A", "B", "C", "D"}:
        experiment(mode)
    elif mode == "E":
        quality_failure()
    elif mode == "scale":
        scaling(tuple(map(int, sys.argv[2:])) if len(sys.argv) > 2 else (1, 3))
    elif mode == "down":
        subprocess.run(["docker", "rm", "-f", "k5-day14-observability-load"], check=False, stdout=subprocess.DEVNULL)
        run([*COMPOSE, "down", "-v"], "stack-down")
    else:
        {"up": up, "traces": traces, "scale": scaling, "diagnostics": diagnostics}[mode]()
