"""Smoke-test the actual Part 6 Compose wiring without exposing its API key."""
import json
from pathlib import Path
import secrets
import subprocess
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "06-lab-complete"
REPORTS = ROOT / "reports"
COMPOSE = ["docker", "compose", "-p", "k5-day14-final"]


def request(path, body=None, key=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["X-API-Key"] = key
    req = urllib.request.Request("http://127.0.0.1:8000" + path, headers=headers,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        response = urllib.request.urlopen(req, timeout=10)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return {"status": response.status, "body": json.loads(response.read())}


def run(args, name):
    with (REPORTS / f"{name}.txt").open("w") as log:
        subprocess.run(args, cwd=DIRECTORY, check=True, stdout=log, stderr=subprocess.STDOUT, timeout=240)


if __name__ == "__main__":
    path = DIRECTORY / ".env"
    if not path.exists():
        text = (DIRECTORY / ".env.example").read_text()
        path.write_text(text.replace("AGENT_API_KEY=\n", "AGENT_API_KEY=" + secrets.token_urlsafe(32) + "\n"))
    # Parse only our simple dotenv template; never print or serialize this value.
    config = dict(line.split("=", 1) for line in path.read_text().splitlines() if line and not line.startswith("#"))
    key = config["AGENT_API_KEY"]
    if not key:
        raise RuntimeError("An existing .env has an empty API key; configure it locally")
    result = {}
    try:
        run([*COMPOSE, "up", "-d", "--build", "--wait", "--wait-timeout", "90"], "final-stack-start")
        result["health"] = request("/health")
        result["ready"] = request("/ready")
        result["no_key"] = request("/ask", {"question": "Docker?"})
        result["valid_key"] = request("/ask", {"question": "Docker?"}, key)
        result["blank_input"] = request("/ask", {"question": "  "}, key)
        assert [result[name]["status"] for name in ("health", "ready", "no_key", "valid_key", "blank_input")] == [200, 200, 401, 200, 422]
        run([*COMPOSE, "stop", "redis"], "final-redis-stop")
        result["redis_down_health"] = request("/health")
        result["redis_down_ready"] = request("/ready")
        result["redis_down_ask"] = request("/ask", {"question": "Hello"}, key)
        assert [result[name]["status"] for name in ("redis_down_health", "redis_down_ready", "redis_down_ask")] == [200, 503, 503]
        (REPORTS / "final-stack.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
        print("Part 6 Compose: health, readiness, auth, validation, Redis outage PASS")
    finally:
        run([*COMPOSE, "down", "-v"], "final-stack-stop")
