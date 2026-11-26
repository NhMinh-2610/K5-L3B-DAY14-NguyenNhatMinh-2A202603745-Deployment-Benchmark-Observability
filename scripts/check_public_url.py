"""Verify the four CP6 HTTP statuses without printing or saving the API key.

Usage: AGENT_API_KEY=<set privately> python scripts/check_public_url.py https://...onrender.com
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request


class SameOriginRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        old = urllib.parse.urlsplit(request.full_url)
        new = urllib.parse.urlsplit(new_url)
        if (old.scheme, old.netloc) != (new.scheme, new.netloc):
            raise urllib.error.URLError("Refusing to forward credentials to a different origin")
        return super().redirect_request(request, fp, code, message, headers, new_url)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    args = parser.parse_args()
    if urllib.parse.urlsplit(args.url).scheme != "https":
        parser.error("Use the HTTPS public service URL")
    key = os.getenv("AGENT_API_KEY", "")
    if not key:
        parser.error("Set AGENT_API_KEY privately in the environment; never pass it in the URL")
    opener = urllib.request.build_opener(SameOriginRedirect)
    checks = []
    for path, authorized, expected in [("/health", False, 200), ("/ready", False, 200),
                                       ("/ask", False, 401), ("/ask", True, 200)]:
        headers = {"Content-Type": "application/json"}
        if authorized:
            headers["X-API-Key"] = key
        request = urllib.request.Request(args.url.rstrip("/") + path, headers=headers,
                                         data=b'{"question":"Hello"}' if path == "/ask" else None)
        try:
            with opener.open(request, timeout=90) as response:
                status = response.status
        except urllib.error.HTTPError as error:
            status = error.code
            error.close()
        checks.append({"path": path, "authorized": authorized, "status": status,
                       "expected": expected, "passed": status == expected})
        print(f"{path} auth={authorized}: {status} (expected {expected})", flush=True)
    report = {"url": args.url, "recorded_at": datetime.now(timezone.utc).isoformat(), "checks": checks}
    destination = Path(__file__).resolve().parents[1] / "reports/public-checks.json"
    destination.write_text(json.dumps(report, indent=2))
    raise SystemExit(0 if all(check["passed"] for check in checks) else 1)


if __name__ == "__main__":
    main()
