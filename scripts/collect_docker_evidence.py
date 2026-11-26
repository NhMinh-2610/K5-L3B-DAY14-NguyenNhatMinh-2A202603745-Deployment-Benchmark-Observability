"""Build and exercise lesson containers without touching unrelated Docker data."""
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
REPORTS.mkdir(exist_ok=True)


def run(command, name, cwd=ROOT, timeout=1200):
    print("Running:", " ".join(command), flush=True)
    with (REPORTS / f"{name}.txt").open("w") as log:
        result = subprocess.run(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
    if result.returncode:
        raise RuntimeError((REPORTS / f"{name}.txt").read_text()[-3000:])


def request(url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as response:
        return {"status": response.status, "body": json.loads(response.read())}


def wait_ready(url):
    for _ in range(90):
        try:
            if request(url)["status"] == 200:
                return
        except OSError:
            time.sleep(1)
    raise TimeoutError(url)


def docker_lesson():
    results = {}
    for variant in ("develop", "production"):
        run(["docker", "build", "-f", f"02-docker/{variant}/Dockerfile", "-t",
             f"k5-day14-{variant}", "."], f"docker-build-{variant}")
        info = json.loads(subprocess.check_output([
            "docker", "image", "inspect", f"k5-day14-{variant}"], text=True))[0]
        results[variant] = {"image_id": info["Id"], "size_bytes": info["Size"]}
    run(["docker", "images", "--filter", "reference=k5-day14*", "--format",
         "{{.Repository}} {{.Tag}} {{.Size}}"], "docker-images")
    name = "k5-day14-develop-test"
    run(["docker", "run", "-d", "--name", name, "-p", "127.0.0.1:18001:8000",
         "k5-day14-develop"], "docker-develop-start")
    try:
        wait_ready("http://127.0.0.1:18001/openapi.json")
        results["develop_request"] = request("http://127.0.0.1:18001/ask?question=Hello", {})
    finally:
        subprocess.run(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL, check=True)
    directory = ROOT / "02-docker/production"
    (directory / ".env.local").touch(exist_ok=True)
    compose = ["docker", "compose", "-p", "k5-day14-docker"]
    try:
        run([*compose, "up", "-d", "--build", "--wait", "--wait-timeout", "180"], "docker-stack-start", directory)
        results["nginx_health"] = request("http://127.0.0.1/health")
        results["nginx_ask"] = request("http://127.0.0.1/ask", {"question": "Docker deployment"})
    finally:
        run([*compose, "down", "-v"], "docker-stack-stop", directory)
    (REPORTS / "docker-lesson.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))


def scaling():
    directory = ROOT / "05-scaling-reliability/production"
    (directory / ".env.local").touch(exist_ok=True)
    compose = ["docker", "compose", "-p", "k5-day14-scaling"]
    try:
        run([*compose, "up", "-d", "--build", "--scale", "agent=3", "--wait",
             "--wait-timeout", "180"], "scaling-start", directory)
        run([sys.executable, "test_stateless.py"], "scaling-stateless", directory)
        run([*compose, "ps"], "scaling-instances", directory)
    finally:
        run([*compose, "down", "-v"], "scaling-stop", directory)


if __name__ == "__main__":
    {"docker": docker_lesson, "scaling": scaling}[sys.argv[1]]()
