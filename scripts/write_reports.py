"""Assemble Markdown from recorded evidence. Run under WSL for long paths."""
import csv
import json
from pathlib import Path
import re
from datetime import datetime, timedelta, timezone

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OBS = REPORTS / "observability"
BENCH = ROOT / "06-lab-complete/benchmark-observability"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else None


def value(response):
    results = response.get("data", {}).get("result", []) if response else []
    return float(results[0]["value"][1]) if results else None


def output(name, text):
    (ROOT / name).write_text(text, encoding="utf-8")


def mission():
    docker = read(REPORTS / "docker-lesson.json")
    sizes = "Chưa có số đo Docker; xem trạng thái thực thi."
    if docker:
        old, new = docker["develop"]["size_bytes"], docker["production"]["size_bytes"]
        displays = {}
        for line in (REPORTS / "docker-images.txt").read_text(encoding="utf-8").splitlines():
            repository, _, size = line.split()
            displays[repository] = size
        old_display = displays["k5-day14-develop"]
        new_display = displays["k5-day14-production"]
        def display_bytes(text):
            number, unit = re.fullmatch(r"([0-9.]+)([A-Za-z]+)", text).groups()
            return float(number) * {"B": 1, "kB": 1e3, "MB": 1e6, "GB": 1e9}[unit]
        display_reduction = (1 - display_bytes(new_display) / display_bytes(old_display)) * 100
        sizes = (
            f"`docker images` hiển thị develop **{old_display}**, production **{new_display}**, giảm khoảng **{display_reduction:.1f}%** "
            "theo số làm tròn. Kết quả `docker image inspect .Size` trong JSON: "
            f"{old:,} và {new:,} byte, giảm **{(1-new/old)*100:.2f}%**. "
            "Giữ nguyên cả hai kết quả và ghi rõ lệnh đo, không trộn hai cách hiển thị. "
            "Bằng chứng: [docker-images.txt](reports/docker-images.txt), [docker-lesson.json](reports/docker-lesson.json)."
        )
    readiness = (REPORTS / "production-readiness.txt").read_text(encoding="utf-8")
    checklist = readiness[readiness.index("  📋 Checklist Deliverable"):].strip()
    scaling = (REPORTS / "scaling-stateless.txt").read_text(encoding="utf-8") if (REPORTS / "scaling-stateless.txt").exists() else "Chưa chạy xong."
    text = """# Mission Answers — Day 14

## Part 1 — Localhost vs Production

### 1.1 Các anti-pattern và ý nghĩa (kèm dòng code đối chiếu)

Trong `01-localhost-vs-production/develop/app.py` có 6 anti-pattern chính đã được sửa trong `01-localhost-vs-production/production/app.py`:

1. **Hardcode secret trong source code** (`develop/app.py` dòng 17–18: `OPENAI_API_KEY = "sk-hardcoded-..."`, `DATABASE_URL = "postgresql://admin:password123@..."`) → lộ credential ngay khi push Git. Bản `production/app.py` (dòng 24) tách cấu hình sang `from config import settings` đọc từ biến môi trường.
2. **In secret và dùng `print()` thay cho structured logging** (`develop/app.py` dòng 33–38, đặc biệt dòng 34: `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")`) → lộ API key ra stdout/log và không parse tự động được. Bản `production/app.py` (dòng 28–32, 49–55, 111–122) dùng `logging` định dạng JSON và tuyệt đối không ghi secret.
3. **Không có quản lý cấu hình theo môi trường** (`develop/app.py` dòng 21–22: `DEBUG = True`, `MAX_TOKENS = 500`) → phải sửa code khi chuyển giữa dev/staging/prod. Bản `production/app.py` nạp và kiểm tra qua `settings`.
4. **Thiếu health check và readiness probe** (`develop/app.py` dòng 42–43) → nền tảng cloud không biết process còn sống hay đã sẵn sàng nhận tải. Bản `production/app.py` bổ sung `GET /health` (dòng 135–149) và `GET /ready` (dòng 152–161).
5. **Thiếu quy trình graceful shutdown** (`develop/app.py` tắt đột ngột khi nhận tín hiệu dừng) → làm đứt request đang xử lý. Bản `production/app.py` quản lý vòng đời qua `lifespan` (dòng 39–67) và bắt `signal.SIGTERM` (dòng 180–189).
6. **Bind cứng `localhost`, cố định `port=8000` và bật `reload=True`** (`develop/app.py` dòng 49–54) → trong container không nhận được kết nối từ bên ngoài, không chạy được trên Railway/Render (nơi `PORT` được cấp động), và tốn tài nguyên watcher ở production. Bản `production/app.py` (dòng 194–199) bind `host=settings.host` (`0.0.0.0`), `port=settings.port` (từ `PORT`) và chỉ bật `reload` khi `settings.debug=True`.

### 1.2 Kết quả chạy thật

`POST /ask?question=Hello` trả **200** với body `{"answer": "Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}`. Gửi riêng JSON `{"question":"Hello"}` không có query param trả **422** vì bản develop nhận `question` qua query. Bản production trả `/health` **200** (`{"status": "ok", ...}`) và `/ready` **200** (`{"ready": true}`). Xem [lesson-checks.json](reports/lesson-checks.json).

### 1.3 So sánh

| Thành phần | Develop | Production | Ý nghĩa |
|---|---|---|---|
| Config | Giá trị cố định | Environment + validation | Một image dùng được ở nhiều môi trường |
| Health/readiness | Thiếu | Có endpoint riêng | Phân biệt sống và sẵn sàng phục vụ |
| Logging | print, lộ fake key | Có cấu trúc | Tìm sự kiện và điều tra lỗi |
| Shutdown | Thiếu lifecycle | Lifespan cleanup | Hoàn tất request trước khi thoát |
| Server | localhost, reload | Bind theo config | Nhận traffic ngoài process và tránh reload production |

Part 6 dùng `json.dumps` cho formatter để cả exception nhiều dòng vẫn nằm trong một JSON object hợp lệ.

## Part 2 — Docker

### 2.1 Dockerfile cơ bản

1. Base image `python:3.11` cung cấp Python và hệ thống nền.
2. `WORKDIR /app` đặt thư mục cho các lệnh sau và khi khởi động container.
3. Copy requirements trước source giúp tái sử dụng layer cài thư viện khi chỉ sửa code.
4. `ENTRYPOINT` xác định chương trình chính; `CMD` cung cấp lệnh/đối số mặc định có thể ghi đè khi chạy. Dùng exec form để signal tới process chính đúng cách.

### 2.2–2.3 Build, chạy và kích thước

""" + sizes + """

Container develop nhận query và trả 200. Multi-stage giữ gcc/build dependencies trong builder; runtime chỉ có Python, thư viện và source. Base slim cũng đóng góp đáng kể vào chênh lệch dung lượng.

### 2.4 Compose stack

```mermaid
flowchart LR
    Client --> Nginx
    Nginx --> Agent
    Agent -. cấu hình .-> Redis
    Agent -. cấu hình .-> Qdrant
```

Nginx là cổng vào; agent chạy API; Redis dành cho state/cache; Qdrant dành cho vector search. Trong mẫu Part 2, mock agent chưa thực hiện truy vấn Redis/Qdrant dù Compose đã khai báo chúng. `/health` và `POST /ask` qua Nginx thực tế trả **200**. `HEALTHCHECK` báo trạng thái; riêng trạng thái unhealthy không tự làm Docker restart process.

## Part 3 — Cloud Deployment

Nền tảng chọn: **Railway** (project `discerning-passion`, environment `production`). Agent lấy source ở `06-lab-complete/`, Redis là service riêng cùng project (`redis:8.2`); `REDIS_URL` dùng reference variable `${{Redis.REDIS_URL}}` và `AGENT_API_KEY` đặt riêng trên cloud.

- **Public URL:** https://day14-agent-production-7ac0c80f.up.railway.app
- **Kết quả 4 lệnh kiểm tra CP6:** `GET /health` → **200**, `GET /ready` → **200**, `POST /ask` (không có key) → **401**, `POST /ask` (có `X-API-Key`) → **200**. Bằng chứng lưu tại [public-checks.json](reports/public-checks.json), [railway-deployment.json](reports/railway-deployment.json) và [DEPLOYMENT.md](DEPLOYMENT.md).
- **Ảnh chụp triển khai:** [dashboard.png](screenshots/dashboard.png) · [running.png](screenshots/running.png) · [test.png](screenshots/test.png).

Theo [tài liệu Railway hiện tại](https://docs.railway.com/config-as-code), service mới không dùng được Config as Code cũ. Giữ `railway.toml` cho checker; deployment thực tế cấu hình Docker/healthcheck (`/health`, timeout 60s, `ON_FAILURE` max 3) qua Railway Settings / GraphQL API. `render.yaml` giữ để so sánh và làm nền tảng thay thế.

| Railway TOML | Render YAML |
|---|---|
| Khai báo builder Dockerfile và healthcheck | Khai báo web service, rootDir, plan và datastore |
| Redis thường được thêm dưới dạng service riêng trong project | Blueprint hiện khai báo luôn Key Value và nối bằng `fromService` |
| Cấu hình dạng TOML | Cấu hình dạng YAML |
| PORT được platform cấp | PORT được platform cấp |

Cloud Run: đọc `cloudbuild.yaml` và `service.yaml` trong phần ví dụ cloud.
Pipeline chạy test trước khi build image. Image được gắn tag theo commit, push lên registry rồi deploy Cloud Run.
Service config mô tả port, tài nguyên, concurrency, scale và probes; secret tham chiếu Secret Manager.
Đây là pipeline mẫu để giải thích; không tạo tài khoản hoặc triển khai GCP trong bài K5.

## Part 4 — API Security

### Authentication và kết quả

API key kiểm tra shared secret ở `X-API-Key`; JWT mang thông tin định danh/role/expiry và chữ ký để server xác minh mà không tra session DB ở mỗi request. JWT vẫn cần bảo vệ signing secret, kiểm tra thời hạn và có phương án thu hồi khi cần.

Kết quả thật: thiếu API key **401**, key hợp lệ **200**; thiếu JWT **401**. Đăng nhập mẫu `student` (`POST /auth/token`), gửi vòng lặp 12 request kèm `Authorization: Bearer <REDACTED_JWT>`: **10 lần đầu 200, từ lần 11–12 trả 429**. Token đã được che. Xem đầy đủ trong [gateway-http.txt](reports/gateway-http.txt) và [lesson-checks.json](reports/lesson-checks.json):

```http
# 1) Thiếu API key / thiếu JWT -> 401 Unauthorized
HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Authentication required. Include: Authorization: Bearer <token>"}

# 2) Có JWT hợp lệ (request 1..10 với tài khoản student, giới hạn 10 req/phút) -> 200 OK
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:16:10 GMT
server: uvicorn
content-length: 196
content-type: application/json

{"question":"What is Docker?","answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!","usage":{"requests_remaining":9,"budget_remaining_usd":1.9e-05}}

# 3) Vượt ngưỡng rate limit (request 11..12) -> 429 Too Many Requests
HTTP/1.1 429 Too Many Requests
date: Thu, 26 Nov 2026 08:16:11 GMT
server: uvicorn
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795681032
retry-after: 59
content-length: 98
content-type: application/json

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

Role `admin` chọn limiter riêng 100 request/phút, còn `student` dùng 10 request/phút. Admin vẫn chịu giới hạn và cost guard; đây là phân quyền theo role trong mẫu Part 4.

### Sliding window và cost guard

Sliding window loại timestamp cũ khỏi 60 giây rồi đếm request còn lại. Part 4 mẫu dùng RAM nên mỗi worker có giới hạn riêng; Part 6 chuyển sang Redis và Lua nguyên tử để các worker cùng kiểm tra/ghi nhận một giới hạn.

Rate limit bảo vệ tốc độ, cost guard bảo vệ ngân sách: một request có thể dùng nhiều token dù tần suất thấp. Kiểm tra budget trước LLM, ghi chi phí sau LLM. Part 6 cộng chi phí vào Redis theo ngày UTC và expire lúc ngày kết thúc. Giá/token là mô phỏng của lab; token Part 6 ước lượng bằng số từ, không phải usage của nhà cung cấp thật. Với nhiều request đồng thời, mô hình kiểm tra trước/ghi sau có thể vượt ngân sách bằng phần request đang xử lý; production có thể cần reservation/quota trước khi gọi provider.

## Part 5 — Scaling & Reliability

`/health` trả lời process còn sống; `/ready` xác nhận dependency cần thiết hoạt động. Redis hỏng: Part 6 vẫn `/health` 200 nhưng `/ready` 503, tránh restart vô ích khi chỉ dependency lỗi. Graceful shutdown dừng nhận việc mới và hoàn tất request đang xử lý trước khi đóng kết nối.

State trong RAM bị chia cắt giữa các instance và mất khi restart. Redis lưu session chung nên Nginx có thể chuyển request sang instance khác. Test Part 5 gửi 5 câu trong một session rồi đọc lại history, không tự tắt instance. Mẫu Part 5 có fallback RAM để minh họa; Part 6 trả 503 nếu các guard Redis không dùng được, tránh âm thầm mất giới hạn.

### Kết quả script stateless

```text
""" + scaling + """
```

## Part 6 — Agent production

Luồng `/ask`: validate JSON → xác thực → rate limit → kiểm tra budget → mock LLM → ghi cost → response. API trả 401/429/402 tương ứng các guard; Redis lỗi trả 503 và lỗi bất ngờ không lộ stack trace cho client. Log JSON có request_id, route, status và latency, không ghi nội dung key.

Checker đầy đủ chạy trong Debian WSL2, giữ nguyên script chấm và golden dataset. Bằng chứng đầy đủ: [production-readiness.txt](reports/production-readiness.txt).

```text
""" + checklist + """
```

PASS 12/12 xác nhận các tiêu chí local và config deploy; URL public thực tế `https://day14-agent-production-7ac0c80f.up.railway.app` đã được xác minh riêng ở CP6 đạt đủ 4/4 kiểm tra ([public-checks.json](reports/public-checks.json)).

## Part 7 — Benchmark và observability

Counter chỉ tăng để đếm request/token/cost; Gauge tăng giảm để đo request đang xử lý; Histogram lưu phân bố latency/độ dài câu hỏi. `agent_question_length_chars` dùng bucket thay vì gắn mỗi độ dài làm label. Route dùng template hoặc `unmatched`, tránh hàng nghìn URL bot tạo hàng nghìn time series.

SLI là số đo, SLO là mục tiêu và error budget là phần lỗi cho phép trong cửa sổ đo. p95/p99 cho thấy trải nghiệm nhóm request chậm mà average che khuất. RAG thêm retrieval/context nên thường tăng token và latency nhưng cải thiện chất lượng; phải xem cả cost/câu đúng.

Baseline v2 thiếu tài liệu JWT và HPA: thêm kiến thức về token/chữ ký/hết hạn, CPU/memory/custom metrics, không sửa đáp án. Eval cuối đạt **23/23**, không regression. Job [.github/workflows/eval.yml](.github/workflows/eval.yml) fail khi accuracy <85%; yêu cầu cuối của bài vẫn là 100%.

Các số đo, trace và thí nghiệm chi tiết nằm trong [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md).

## AI log

### 2026-11-26 — Codex

- Hỏi: lập kế hoạch và giải thích lab; chuẩn bị WSL nhẹ; thực hiện lab; ban đầu chọn Render, sau đổi sang Railway và yêu cầu hoàn tất cloud, ảnh, tài liệu.
- Nhận: hướng dẫn, triển khai Part 6, bổ sung metric/JWT/HPA, runner thu thập bằng chứng và báo cáo. AI trực tiếp chạy checker, API mẫu, load test, eval và các bước Docker ghi trong report.
- Tự kiểm tra của AI: lưu đầu ra thật trong `reports/`, giữ nguyên checker/dataset, kiểm tra lỗi theo từng chặng. Lần push đầu bị kiểm duyệt tự động chặn; ngày 2026-11-26 người học đã yêu cầu rõ việc commit/push lên repo cá nhân.

### 2026-11-26 — Antigravity (Gemini)

- Hỏi: đọc dự án, kiểm tra những công việc còn lại và thực hiện lần lượt phần deploy cloud Railway (CP6), kiểm tra 4 mã HTTP trên URL public, xuất 3 ảnh chụp bằng chứng và cập nhật tài liệu nộp bài.
- Nhận: liên kết project `discerning-passion` trên Railway sau khi người học đăng nhập Railway CLI; khởi tạo service `Redis` và `day14-agent`; cấu hình biến môi trường (`ENVIRONMENT`, `AGENT_API_KEY` qua stdin không lộ secret, `REDIS_URL=${{Redis.REDIS_URL}}`, `RATE_LIMIT_PER_MINUTE=10`, `DAILY_BUDGET_USD=1.0`), đồng bộ target port `8080` và healthcheck `/health` qua Railway CLI/API; chạy `scripts/check_public_url.py` và kết xuất 3 ảnh chụp `screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png` từ dữ liệu trạng thái/log thực tế.
- Tự kiểm tra: xác minh `https://day14-agent-production-7ac0c80f.up.railway.app` trả đúng `200 / 200 / 401 / 200` trong `reports/public-checks.json`; kiểm tra 7/7 ảnh trong `screenshots/`, tính nguyên vẹn SHA256 của `check_production_ready.py` và `golden_dataset.jsonl`, và đảm bảo không có secret/email/số điện thoại trong các file commit.
"""
    output("MISSION_ANSWERS.md", text)


def benchmark():
    for source in (BENCH / "develop/reports").glob("*.json"):
        (REPORTS / source.name).write_bytes(source.read_bytes())
    csv_source = BENCH / "production/benchmark-results"
    (ROOT / "benchmark-results").mkdir(exist_ok=True)
    if csv_source.exists():
        for source in csv_source.glob("*.csv"):
            (ROOT / "benchmark-results" / source.name).write_bytes(source.read_bytes())
    date = datetime.now(timezone(timedelta(hours=7))).strftime("%Y-%m-%d")
    text = f"""# Benchmark & Observability Report — Day 14

**Họ tên:** Nguyễn Nhật Minh — 2A202603745

**Ngày chạy:** {date} (GMT+7)

**Môi trường:** Windows 11, Debian 13 WSL2, Python 3.13.5, RAM máy khoảng 8 GB, Docker Desktop. Một số phép đo local diễn ra trong lúc Docker đang build; đây là số đo trên máy lab, không phải cam kết năng lực production. Mock LLM có jitter/lỗi ngẫu nhiên nên mẫu 300 request có dao động.

## 1. SLO

| SLI | Mục tiêu | Lý do |
|---|---|---|
| p95 /ask local | ≤500 ms | Ngưỡng mặc định của load_test.py |
| Error rate local | ≤2% | Ngưỡng mặc định của load_test.py |
| Accuracy sau sửa KB | 100%, không regression | Yêu cầu CP7 / 23 câu |

Rule production dùng ngưỡng riêng của đề: error >5% trong 1 phút, p95 >1 giây trong 2 phút, instance không scrape được 30 giây, cost burn >2 USD/giờ trong 2 phút. Không thay rule để lấy ảnh firing.

## 2. Benchmark hiệu năng

### 2.1 Concurrency

| Concurrency | RPS | p50 ms | p95 ms | p99 ms | Error rate | SLO |
|---|---:|---:|---:|---:|---:|---|
"""
    for concurrency in (1, 10, 50, 100):
        report = read(REPORTS / f"load_v2_c{concurrency}.json")
        latency = report["latency_ms"]
        text += f"| {concurrency} | {report['rps']} | {latency['p50']} | {latency['p95']} | {latency['p99']} | {report['error_rate']:.2%} | {'PASS' if report['slo']['passed'] else 'FAIL'} |\n"
    text += "\nRPS không tăng tuyến tính: concurrency tăng thêm phần chờ, tranh chấp CPU/event loop và ảnh hưởng request chậm. Không kết luận bottleneck từ concurrency đơn lẻ; cần đối chiếu latency từng span và tài nguyên.\n\n### 2.2 Tail latency\n\n| MOCK_SLOW_RATE | avg ms | p95 ms | p99 ms |\n|---|---:|---:|---:|\n"
    for slow in ("0", "0.03", "0.1"):
        report = read(REPORTS / f"load_v2_slow_{slow}.json")
        latency = report["latency_ms"]
        text += f"| {slow} | {latency['avg']} | {latency['p95']} | {latency['p99']} |\n"
    text += "\np99 nhạy với các request chậm hiếm gặp; khi tỷ lệ chậm vượt 5%, p95 cũng tăng rõ. Average làm loãng tác động của nhóm này. Không suy diễn mọi khác biệt p95 đều do chỉnh slow rate vì mock ngẫu nhiên và tải máy có biến động.\n\n## 3. Chất lượng\n\n| Phiên bản | Đúng/tổng | Accuracy | Avg tokens/câu | Cost USD | Cost/câu đúng USD | Gate |\n|---|---|---:|---:|---:|---:|---|\n"
    for name in ("v1", "v2", "v2_fixed"):
        report = read(REPORTS / f"eval_{name}.json")
        text += f"| {name} | {report['passed']}/{report['total']} | {report['accuracy']:.2%} | {report['avg_tokens']} | {report['total_cost_usd']:.6f} | {report['cost_per_correct_usd']:.8f} | {'PASS' if report['quality_gate']['passed'] else 'FAIL'} |\n"
    text += "\nHai lỗi baseline: `security-02` thiếu token/hết hạn/chữ ký; `scaling-03` thiếu CPU/memory/custom metrics. Bổ sung hai tài liệu JWT/HPA vào KNOWLEDGE_BASE và restart v2. Eval cuối dùng `--min-accuracy 1.0 --baseline reports/eval_v2.json`; 2 câu cải thiện, 0 regression. Cost là mô phỏng theo token ước lượng, không phát sinh phí LLM thật.\n\nCI chạy agent v2, tắt fault ngẫu nhiên để quality gate ổn định, fail nếu accuracy <85%. Bản cuối nộp bài vẫn yêu cầu 100%. SLO hiệu năng FAIL được giữ làm bằng chứng và phân tích, không sửa số đo.\n\n## 4. Observability\n\n"
    for label, filename in (("Grafana đang có tải", "grafana-dashboard.png"), ("Trace chậm", "jaeger-slow-trace.png"),
                            ("Trace lỗi", "jaeger-error-trace.png"), ("Ít nhất hai alert cùng firing", "prometheus-alert-firing.png")):
        exists = (ROOT / "screenshots" / filename).exists()
        text += f"- [{'x' if exists else ' '}] {label}: `screenshots/{filename}`\n"
    text += "\n### 4.1 Thí nghiệm fault injection\n\n| Thí nghiệm | Thiết lập | Kết quả / thời gian đo thật | Panel phản ánh |\n|---|---|---|---|\n"
    descriptions = {"A": "MOCK_ERROR_RATE=0.2", "B": "MOCK_SLOW_RATE=0.3, giữ error=0.2 từ A để chụp hai alert", "C": "LLM_MODEL=mock-llm-large", "D": "pause 1/2 instance, sau đo unpause"}
    panels = {"A": "Error rate", "B": "Latency p95 và Error rate", "C": "Cost burn rate", "D": "RPS theo instance / target up"}
    for name, description in descriptions.items():
        report = read(OBS / f"{name}-result.json")
        result = (f"{', '.join(report.get('firing', []))}; {report['elapsed_seconds']} giây" if report and report["observed"]
                  else "Chưa quan sát được / chưa chạy xong")
        text += f"| {name} | {description} | {result} | {panels[name]} |\n"
    quality = read(REPORTS / "eval_production_v1.json")
    timeline = read(OBS / "E-timeline.json")
    if quality and timeline:
        firing = sorted({a["labels"]["alertname"] for item in timeline for a in item["response"]["data"]["alerts"] if a["state"] == "firing"})
        text += f"| E | AGENT_VERSION=v1 | Accuracy {quality['accuracy']:.2%}; firing quan sát: {firing}; cửa sổ {timeline[-1]['elapsed_seconds']} giây | Cần quality metric riêng |\n"
    else:
        text += "| E | AGENT_VERSION=v1 | Chưa đo xong | |\n"
    text += "\nA/B/C tính từ lúc áp dụng cấu hình; D tính từ lúc pause. Timeline API được lưu trong `reports/observability/`. Lỗi chất lượng cần eval định kỳ/canary hoặc quality metric; latency và HTTP status tốt không bảo đảm câu trả lời đúng. `docker pause` giữ target trong DNS; `stop` có thể làm target biến mất nên không còn series `up == 0`. Lỗi 504 ở Nginx có thể không xuất hiện trong counter 5xx của agent; cần quan sát cả tầng gateway.\n"
    measurement = read(OBS / "B-metrics.json")
    if measurement:
        series = measurement['rps_by_instance']['data']['result']
        traffic = ', '.join(f"{item['metric']['instance']}: {float(item['value'][1]):.2f} req/s" for item in series)
        text += f"\nSnapshot B: p95={value(measurement['p95_seconds']):.3f} giây; avg={value(measurement['avg_seconds']):.3f} giây. p95 lớn hơn average cho thấy nhóm request bị chậm đáng kể. Traffic: {traffic}; hai instance nhận tải gần đều trong snapshot này. Chi tiết và tokens: [B-metrics.json](reports/observability/B-metrics.json). Input context/system prompt của RAG có thể dài hơn câu trả lời nên input tokens/s thường cao hơn output. Nginx chặn `/metrics` bằng 404 để tránh lộ thông tin nội bộ; Prometheus scrape trực tiếp agent trong mạng nội bộ.\n"
    slow = read(OBS / "slow-trace.json")
    if slow:
        root_duration = max(s["duration"] for s in slow["spans"])
        spans = [s for s in slow["spans"] if s["operationName"].startswith("chat ") or "retrieve" in s["operationName"]]
        bottleneck = max(spans, key=lambda s: s["duration"])
        text += f"\n### 4.2 Debug trace\n\nTrace `{slow['traceID']}` dài {root_duration/1000:.2f} ms. Span công việc chậm nhất `{bottleneck['operationName']}`: {bottleneck['duration']/1000:.2f} ms ({bottleneck['duration']/root_duration:.1%} tổng thời gian). JSON trace và log cùng trace_id ở `reports/observability/slow-trace.json` và `trace-matched-logs.jsonl`.\n"
        lines = (OBS / 'trace-matched-logs.jsonl').read_text(encoding='utf-8').splitlines()
        matched = next(line for line in lines if slow['traceID'] in line)
        text += '\n```json\n' + matched + '\n```\n'
    text += "\n## 5. Scaling — Locust headless, 100 users, spawn rate 10, 2 phút\n\n| Instance | RPS | p50 ms | p95 ms | p99 ms | Failures |\n|---|---:|---:|---:|---:|---:|\n"
    scale_rows = {}
    for count in (1, 3):
        source = ROOT / f"benchmark-results/scale_{count}_stats.csv"
        if source.exists():
            proof = read(OBS / f"scale-{count}-instances.json")
            assert proof.get('csv_near_final_console') and 115 <= proof['measured_seconds'] <= 140
            rows = list(csv.DictReader(source.open()))
            row = next(row for row in rows if row["Name"] == "Aggregated")
            scale_rows[count] = row
            text += f"| {count} | {float(row['Requests/s']):.2f} | {row['50%']} | {row['95%']} | {row['99%']} | {row['Failure Count']}/{row['Request Count']} ({int(row['Failure Count'])/int(row['Request Count']):.2%}) |\n"
        else:
            text += f"| {count} | Chưa đo | | | | |\n"
    text += "\nSố liệu lấy dòng Aggregated (/ask và /health). Mỗi phép đo chỉ có một tải 100 user, đã dừng tải chaos 30 user. Dùng `docker compose run --no-deps` để Locust không tự đưa agent về deploy.replicas=2. CSV ghi trong Docker volume Linux rồi copy sau khi process thoát. Kiểm tra đúng replica, container không đổi và CSV bao phủ gần đủ 120 giây. Locust xuất CSV định kỳ, nên request hoàn tất lúc shutdown có thể chỉ có trong console cuối; chênh lệch được ghi rõ, không sửa CSV. Xem `reports/observability/scale-1-instances.json` và `scale-3-instances.json`.\n\nHai cặp đo trước được giữ riêng: `invalid-scale-compose-dependencies/` bị sai số replica; `scale-bind-io-diagnostic/` có CSV lượt 1 dừng ở giây 40 dù console chạy đủ 2 phút. Không dùng chúng trong bảng cuối và không xoá các kết quả lỗi.\n"
    for count in (1, 3):
        proof = read(OBS / f'scale-{count}-instances.json')
        if proof and proof.get('csv_near_final_console'):
            text += f"\nLượt {count}: CSV {proof['csv_requests']} request / {proof['csv_failures']} lỗi, khoảng {proof['measured_seconds']:.2f} giây; console cuối {proof['final_console_requests']} request / {proof['final_console_failures']} lỗi. Exit code {proof['locust_exit_code']} của Locust phản ánh có request lỗi; không bỏ qua khi phân tích.\n"
    if len(scale_rows) == 2:
        one, three = scale_rows[1], scale_rows[3]
        text += f"\nTừ 1 lên 3 instance: RPS thay đổi {float(three['Requests/s'])/float(one['Requests/s']):.2f} lần; p95 từ {one['95%']} lên {three['95%']} ms. Đây là hai lượt tuần tự trên cùng máy, chưa đủ để suy ra năng lực production hay quan hệ nhân quả duy nhất. Scale HTTP không xoá thời gian chờ LLM; còn có CPU quota, gateway và tải từ stack quan sát.\n"
    for count in (1, 3):
        gateway = read(OBS / f'scale-{count}-gateway.json')
        if gateway:
            text += f"\nNginx trong đúng cửa sổ đo {count} instance: " + ', '.join(f"{name}={total}" for name, total in gateway['counts'].items()) + f". Nguồn: [scale-{count}-gateway.json](reports/observability/scale-{count}-gateway.json).\n"
    resources = read(OBS / 'scale-final-resources.json')
    if resources:
        text += "\nMỗi agent giới hạn 0.5 CPU / 256 MiB; snapshot sau lượt cuối ghi lại CPU throttling kể từ khi container tạo, trạng thái OOM và restart trong [scale-final-resources.json](reports/observability/scale-final-resources.json). Đây là bằng chứng cần đối chiếu khi điều tra giới hạn CPU, chưa phải phép đo cô lập để khẳng định nguyên nhân duy nhất.\n"
    text += "\nHai lượt cuối chỉ ghi lỗi mock 503, không có gateway 502/504 trong log Locust. Lượt chẩn đoán trước có timeout và `no live upstreams`, được giữ tại [scale-3-errors.json](reports/observability/scale-3-errors.json). Timeout có thể làm Nginx tạm loại backend theo `max_fails`/`fail_timeout`; timeout đọc đang là 10 giây. Đây là suy luận phù hợp với log chẩn đoán, theo [tài liệu upstream](https://nginx.org/en/docs/http/ngx_http_upstream_module.html) và [proxy](https://nginx.org/en/docs/http/ngx_http_proxy_module.html). Chưa đủ bằng chứng quy lỗi đó riêng cho bind mount hay CPU.\n\n## 6. Kết luận\n\n1. Phải đo cả tail latency và chất lượng, không chỉ average/RPS.\n2. Trace và log cùng trace_id giúp chỉ ra bước chậm; metric chỉ cho biết xu hướng tổng hợp.\n3. Alert cần điều kiện kéo dài đủ `for`; lỗi chất lượng có thể không làm alert hạ tầng firing.\n\nNếu vận hành thật: thêm đo lỗi ở Nginx/synthetic check ngoài hệ thống, quality eval định kỳ, theo dõi ngân sách thực và bảo vệ dữ liệu quan sát. Toàn bộ số đo có nguồn JSON/CSV; phần chưa có bằng chứng được giữ trạng thái chưa hoàn thành.\n"
    output("BENCHMARK_REPORT.md", text)


def deployment():
    destination = ROOT / "DEPLOYMENT.md"
    if destination.exists():
        return
    output("DEPLOYMENT.md", """# Deployment Information

## Public URL

https://day14-agent-production-7ac0c80f.up.railway.app

## Platform

Railway (Project: `discerning-passion` · Environment: `production` · Region: `us-east4 / iad`)
""")


if __name__ == "__main__":
    mission()
    benchmark()
    deployment()
    print("Updated MISSION_ANSWERS.md, BENCHMARK_REPORT.md; initialized DEPLOYMENT.md if absent")
