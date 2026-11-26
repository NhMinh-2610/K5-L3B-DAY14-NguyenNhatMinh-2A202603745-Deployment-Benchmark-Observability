"""Run real lesson APIs and benchmarks under WSL; preserve their outputs.

Usage: python scripts/collect_local_evidence.py samples|benchmark|fixed
No cloud credentials are needed; generated API keys and JWTs are never saved.
Benchmark/eval reports are not overwritten unless --overwrite is explicit.
"""
import contextlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
BENCH = ROOT / "06-lab-complete/benchmark-observability/develop"
REPORTS.mkdir(exist_ok=True)


def http(url, body=None, headers=None):
    payload = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=payload, headers={
        "Content-Type": "application/json", **(headers or {})})
    try:
        response = urllib.request.urlopen(request, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return response.status, json.loads(response.read())


@contextlib.contextmanager
def server(directory, module="app:app", port=None, **environment):
    if port is None:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
    log_path = REPORTS / f"{directory.replace('/', '_')}_{port}.log"
    with log_path.open("w") as log:
        process = subprocess.Popen([
            sys.executable, "-m", "uvicorn", module, "--host", "127.0.0.1",
            "--port", str(port), "--no-access-log"], cwd=ROOT / directory,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **environment},
            stdout=log, stderr=subprocess.STDOUT)
        base = f"http://127.0.0.1:{port}"
        try:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError(f"Server failed: {log_path.read_text()[-2000:]}")
                try:
                    urllib.request.urlopen(base + "/openapi.json", timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.1)
            else:
                raise TimeoutError(base)
            yield base
        finally:
            process.terminate()
            try:
                process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def samples():
    results = {}
    with server("01-localhost-vs-production/develop") as base:
        results["part1_develop_query"] = http(base + "/ask?question=Hello", {})
        results["part1_develop_json_only"] = http(base + "/ask", {"question": "Hello"})
    with server("01-localhost-vs-production/production") as base:
        results["part1_production_health"] = http(base + "/health")
        results["part1_production_ready"] = http(base + "/ready")
    key = secrets.token_hex(24)
    with server("04-api-gateway/develop", AGENT_API_KEY=key) as base:
        results["part4_no_key"] = http(base + "/ask", {"question": "Docker?"})
        results["part4_valid_key"] = http(base + "/ask", {"question": "Docker?"}, {"X-API-Key": key})
    with server("04-api-gateway/production", JWT_SECRET=secrets.token_hex(32)) as base:
        status, login = http(base + "/auth/token", {"username": "student", "password": "demo123"})
        assert status == 200
        token = login["access_token"]
        results["part4_jwt_no_token"] = http(base + "/ask", {"question": "Docker?"})
        outputs = []
        for _ in range(12):
            output = subprocess.run([
                "curl", "-sS", "-i", "-X", "POST", base + "/ask",
                "-H", "Content-Type: application/json", "-H", f"Authorization: Bearer {token}",
                "-d", '{"question":"What is Docker?"}'], capture_output=True, text=True, check=True).stdout
            outputs.append(output.replace(token, "[REDACTED]"))
        (REPORTS / "gateway-http.txt").write_text("\n\n".join(outputs))
        results["part4_jwt_burst_statuses"] = [int(output.split()[1]) for output in outputs]
    (REPORTS / "lesson-checks.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(json.dumps(results, ensure_ascii=False, indent=2), flush=True)


def command(arguments, name):
    destination = BENCH / arguments[arguments.index("--out") + 1]
    if destination.exists() and "--overwrite" not in sys.argv:
        raise FileExistsError(f"Preserve baseline: {destination}; archive it or explicitly pass --overwrite")
    result = subprocess.run([sys.executable, *arguments], cwd=BENCH,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (REPORTS / f"{name}.txt").write_text(result.stdout)
    print(f"{name}: exit {result.returncode}", flush=True)
    # Benchmark failure is data, but a missing report is an execution failure.
    if not destination.exists():
        raise RuntimeError(result.stdout[-2500:])
    return result.returncode


def benchmark():
    directory = str(BENCH.relative_to(ROOT))
    with server(directory, port=8001, AGENT_VERSION="v1") as v1, \
         server(directory, port=8002, AGENT_VERSION="v2") as v2:
        command(["eval/run_eval.py", "--url", v1, "--out", "reports/eval_v1.json"], "eval_v1")
        command(["eval/run_eval.py", "--url", v2, "--baseline", "reports/eval_v1.json",
                 "--out", "reports/eval_v2.json"], "eval_v2")
        for concurrency in (1, 10, 50, 100):
            name = f"load_v2_c{concurrency}"
            command(["load_test.py", "--url", v2, "--requests", "300", "--concurrency",
                     str(concurrency), "--out", f"reports/{name}.json"], name)
        metrics = urllib.request.urlopen(v2 + "/metrics").read().decode()
        (REPORTS / "develop-metrics.txt").write_text(metrics)
    for slow_rate in ("0", "0.03", "0.1"):
        with server(directory, port=8002, AGENT_VERSION="v2", MOCK_SLOW_RATE=slow_rate) as base:
            name = f"load_v2_slow_{slow_rate}"
            command(["load_test.py", "--url", base, "--requests", "300", "--concurrency", "20",
                     "--out", f"reports/{name}.json"], name)


def fixed():
    with server(str(BENCH.relative_to(ROOT)), port=8002, AGENT_VERSION="v2") as base:
        code = command(["eval/run_eval.py", "--url", base, "--min-accuracy", "1.0",
                        "--baseline", "reports/eval_v2.json", "--out", "reports/eval_v2_fixed.json"],
                       "eval_v2_fixed")
        if code:
            raise SystemExit(code)


if __name__ == "__main__":
    {"samples": samples, "benchmark": benchmark, "fixed": fixed}[sys.argv[1]]()
