# Day 14 Lab — Mission Answers

## Part 1 — Localhost vs Production

### Exercise 1.1: Các anti-pattern trong `01-localhost-vs-production/develop/app.py`

1. **Hardcode secret trong source code** (`develop/app.py` dòng 17–18: `OPENAI_API_KEY = "sk-hardcoded-..."`, `DATABASE_URL = "postgresql://admin:password123@..."`): đẩy code lên Git sẽ làm lộ credential ngay lập tức. Bản `production/app.py` (dòng 24) sửa bằng cách đọc cấu hình qua `from config import settings` từ biến môi trường.
2. **Dùng `print()` và in secret ra log** (`develop/app.py` dòng 33–38, đặc biệt dòng 34: `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")`): làm lộ API key trên terminal/log collector và không có cấu trúc để truy vấn tự động. Bản `production/app.py` (dòng 28–32, 49–55, 111–122) dùng `logging` xuất JSON có cấu trúc và không ghi secret.
3. **Không tách cấu hình khỏi code** (`develop/app.py` dòng 21–22: `DEBUG = True`, `MAX_TOKENS = 500`): mỗi khi đổi môi trường (dev/staging/prod) phải sửa code. Bản `production/app.py` quản lý tập trung qua `settings`.
4. **Thiếu health check và readiness probe** (`develop/app.py` dòng 42–43): nền tảng cloud không biết lúc nào container bị treo để restart hoặc lúc nào sẵn sàng nhận traffic. Bản `production/app.py` bổ sung `GET /health` (dòng 135–149) và `GET /ready` (dòng 152–161).
5. **Thiếu graceful shutdown**: tắt process đột ngột làm đứt các request đang xử lý dở. Bản `production/app.py` dùng `lifespan` (dòng 39–67) và xử lý `signal.SIGTERM` (dòng 180–189).
6. **Bind cứng `host="localhost"`, `port=8000` và bật `reload=True`** (`develop/app.py` dòng 49–54): chạy trong container sẽ không nhận được kết nối từ bên ngoài, không tương thích biến `PORT` động của Railway/Render và tốn tài nguyên file watcher. Bản `production/app.py` (dòng 194–199) bind `host=settings.host` (`0.0.0.0`), `port=settings.port` (đọc từ `PORT`) và chỉ bật `reload` khi `settings.debug=True`.

### Exercise 1.2: Kết quả chạy bản develop và production

- Bản `develop`: gọi `curl -X POST "http://localhost:8000/ask?question=Hello"` trả **HTTP 200**:
  ```json
  {"answer": "Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
  ```
  (Nếu gửi JSON body mà không truyền query parameter `question` thì FastAPI trả **HTTP 422** do hàm `ask_agent(question: str)` nhận query param).
- Bản `production`:
  - `GET /health` → **HTTP 200**: `{"status": "ok", "uptime_seconds": 0.2, "version": "1.0.0", "environment": "development", ...}`
  - `GET /ready` → **HTTP 200**: `{"ready": true}`

### Exercise 1.3: Bảng so sánh Develop vs Production

| Feature | Develop | Production | Tại sao quan trọng? |
|---|---|---|---|
| **Config** | Hardcode trực tiếp trong code (`OPENAI_API_KEY`, `DEBUG = True`, `port=8000`) | Đọc từ biến môi trường qua `config.py` (`Settings`) kèm giá trị mặc định và kiểm tra hợp lệ | Giữ cùng một image cho mọi môi trường (dev/staging/prod) và không làm lộ secret trong Git |
| **Health / Readiness** | Không có | Có `GET /health` (liveness) và `GET /ready` (readiness) | Giúp orchestrator/cloud phân biệt khi nào cần restart container (`/health` lỗi) với khi nào tạm ngừng đẩy traffic (`/ready` 503) |
| **Logging** | `print()` tự do, in cả `OPENAI_API_KEY` | Structured JSON logging (`time`, `level`, `event`, `question_length`...), không log secret | Dễ dàng thu thập, lọc và phân tích sự cố trên hệ thống log tập trung mà không rò rỉ khóa bí mật |
| **Shutdown** | Tắt đột ngột khi nhận tín hiệu dừng | Quản lý vòng đời bằng `lifespan` + bắt `SIGTERM`, tắt cờ `is_ready` và chờ request đang chạy hoàn tất | Đảm bảo zero-downtime khi rolling deploy hoặc scale down, không cắt ngang request của người dùng |
| **Server binding** | `host="localhost"`, `port=8000`, `reload=True` | `host="0.0.0.0"`, `port` đọc từ `PORT`, tắt `reload` ở production | Cho phép nhận traffic từ ngoài container/load balancer và chạy ổn định trên các PaaS cấp cổng động |

---

## Part 2 — Docker

### Exercise 2.1: Câu hỏi về Dockerfile cơ bản

1. **Base image (`FROM python:3.11`)**: Cung cấp hệ điều hành Linux nền cùng Python 3.11 runtime và `pip` để cài đặt, chạy ứng dụng.
2. **Working directory (`WORKDIR /app`)**: Tạo và đặt `/app` làm thư mục làm việc mặc định cho các lệnh `COPY`, `RUN`, `CMD` tiếp theo cũng như khi khởi động container.
3. **Tại sao `COPY requirements.txt .` và `pip install` đứng trước `COPY . .`**: Tận dụng cơ chế Docker layer caching. Khi chỉ sửa code Python mà không đổi `requirements.txt`, Docker tái sử dụng hoàn toàn layer đã cài thư viện, rút ngắn thời gian build từ vài phút xuống vài giây.
4. **`CMD` khác gì `ENTRYPOINT`**: `ENTRYPOINT` cố định chương trình thực thi chính của container, còn `CMD` cung cấp lệnh hoặc các tham số mặc định có thể dễ dàng bị ghi đè khi chạy `docker run <image> <custom-cmd>`. Sử dụng exec form (`["uvicorn", ...]`) giúp tiến trình chạy ở PID 1 và nhận trực tiếp tín hiệu `SIGTERM`.

### Exercise 2.2 – 2.3: Build, chạy container và so sánh kích thước image

- Gọi thử container `develop` (`curl -X POST "http://localhost:8000/ask?question=Hello"`) trả **HTTP 200**.
- So sánh kích thước image đo bằng `docker images`:
  - **Develop (`02-docker/develop/Dockerfile`):** `1.67 GB` (`426,320,057` bytes theo `docker image inspect`)
  - **Production (`02-docker/production/Dockerfile`):** `240 MB` (`57,409,224` bytes theo `docker image inspect`)
  - **Chênh lệch:** Giảm **~85.6%** (theo số hiển thị `docker images`) / **86.53%** (theo số byte chính xác).
- **Lý do multi-stage build giảm mạnh dung lượng:** Stage `builder` gánh các công cụ biên dịch (`gcc`, headers, pip cache); stage `runtime` dùng base `python:3.11-slim` nhẹ hơn và chỉ copy môi trường thư viện đã cài (`/opt/venv` hoặc `/root/.local`) cùng mã nguồn ứng dụng, đồng thời chạy bằng user non-root `agent`.

### Exercise 2.4: Docker Compose stack

```mermaid
flowchart LR
    Client(["Client"]) -->|"HTTP :80"| Nginx["Nginx Reverse Proxy"]
    Nginx -->|"proxy_pass :8000"| Agent["Agent Service (FastAPI)"]
    Agent -->|"REDIS_URL :6379"| Redis[("Redis Cache / State")]
    Agent -->|"QDRANT_URL :6333"| Qdrant[("Qdrant Vector DB")]
```

- **Vai trò từng service:**
  - `nginx`: Cổng vào duy nhất (reverse proxy), nhận request từ client và chuyển tiếp tới `agent`, ẩn các service nội bộ.
  - `agent`: Ứng dụng FastAPI xử lý câu hỏi.
  - `redis`: Lưu trữ state chia sẻ (session history, rate limit, cache).
  - `qdrant`: Cơ sở dữ liệu vector phục vụ tìm kiếm ngữ nghĩa (RAG).
- **Kết quả kiểm tra qua Nginx:** `GET /health` và `POST /ask` đều trả **HTTP 200**.

---

## Part 3 — Cloud Deployment

### Exercise 3.1: Triển khai Agent Part 6 lên Railway

- **Nền tảng:** Railway (Project `discerning-passion`, environment `production`, gồm 2 service `day14-agent` và `Redis`).
- **Public URL:** https://day14-agent-production-7ac0c80f.up.railway.app
- **Chi tiết cấu hình & lệnh kiểm tra:** Xem [DEPLOYMENT.md](DEPLOYMENT.md).
- **Kết quả 4 lệnh tự kiểm CP6:**
  - `GET /health` → **200**
  - `GET /ready` → **200**
  - `POST /ask` (không có `X-API-Key`) → **401**
  - `POST /ask` (có `X-API-Key` hợp lệ) → **200**
- **Screenshots:**
  - Dashboard 2 service (`day14-agent` & `Redis`): [screenshots/dashboard.png](screenshots/dashboard.png)
  - Service `day14-agent` đang chạy kèm domain và logs: [screenshots/running.png](screenshots/running.png)
  - Kết quả kiểm tra 4 lệnh HTTP: [screenshots/test.png](screenshots/test.png)

### Exercise 3.2: So sánh `railway.toml` và `render.yaml`

| Tiêu chí | `railway.toml` (Railway) | `render.yaml` (Render Blueprint) |
|---|---|---|
| **Định dạng & phạm vi** | File TOML cấu hình build và deploy cho một service (`[build]`, `[deploy]`). | File YAML (Blueprint) khai báo toàn bộ hạ tầng nhiều service (`services:` gồm cả web service và Redis/Key-Value). |
| **Khai báo Redis & liên kết biến** | Redis được tạo thành một service trong cùng project; biến `REDIS_URL` tham chiếu qua cú pháp `${{Redis.REDIS_URL}}`. | Khai báo trực tiếp service `type: keyvalue` trong cùng file và nối `REDIS_URL` bằng `fromService.property: connectionString`. |
| **Quản lý Secret** | Đặt trên Variables của service (hoặc CLI `railway variable set`), không lưu trong `railway.toml`. | Khai báo khóa trong `envVars` với `generateValue: true` hoặc `sync: false` để Render tự sinh hoặc nhắc nhập trên dashboard. |
| **Healthcheck & Restart** | `healthcheckPath = "/health"`, `healthcheckTimeout = 60`, `restartPolicyType = "ON_FAILURE"`. | `healthCheckPath: /health`, quản lý vòng đời theo `runtime: docker` và `rootDir`. |

### Exercise 3.3: Pipeline CI/CD với GCP Cloud Run (`cloudbuild.yaml` & `service.yaml`)

1. **Test (`pytest`)**: Bước đầu tiên trong `cloudbuild.yaml` dùng image `python:3.11-slim` cài dependencies và chạy bộ test; nếu test fail thì dừng toàn bộ pipeline.
2. **Build & Tag Docker Image**: Bước thứ hai build container image từ `Dockerfile` và gắn 2 tag: mã commit (`$COMMIT_SHA`) để truy vết phiên bản và `latest`.
3. **Push lên Container Registry**: Đẩy các image đã build lên Google Container Registry (`gcr.io/$PROJECT_ID/ai-agent`).
4. **Deploy lên Cloud Run**: Gọi `gcloud run deploy` với image `$COMMIT_SHA`, thiết lập vùng, giới hạn tài nguyên (`1 Gi` RAM, `1` CPU, `min-instances=0`, `max-instances=10`, `concurrency=80`). Trong `service.yaml`, các probe `startupProbe`/`livenessProbe` trỏ vào `/health`, còn `OPENAI_API_KEY` được nạp an toàn từ Google Secret Manager (`secretKeyRef`).

---

## Part 4 — API Security

### Exercise 4.1 – 4.3: Kết quả kiểm tra Authentication (API Key, JWT) và Rate Limiting

- **Bản `develop` (API Key):** Khi không gửi header `X-API-Key`, server trả **401 Unauthorized**; khi gửi đúng `X-API-Key: secret-key-123`, server trả **200 OK**.
- **Bản `production` (JWT + Rate Limit):** Đăng nhập `POST /auth/token` với tài khoản `student` / `demo123` (giới hạn 10 requests/phút), sau đó gọi vòng lặp 12 request tới `POST /ask`: **10 request đầu trả 200 OK, request thứ 11 và 12 trả 429 Too Many Requests** kèm header `Retry-After: 59`.

Output `curl -i` thực tế (đã che JWT token):

```http
# 1) Không gửi API key / không gửi JWT -> 401 Unauthorized
HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Authentication required. Include: Authorization: Bearer <token>"}

# 2) Gửi JWT hợp lệ của student (request 1..10) -> 200 OK
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:16:10 GMT
server: uvicorn
content-length: 196
content-type: application/json

{"question":"What is Docker?","answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!","usage":{"requests_remaining":9,"budget_remaining_usd":1.9e-05}}

# 3) Vượt ngưỡng 10 requests/phút (request 11..12) -> 429 Too Many Requests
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

### Exercise 4.4: Cách thiết kế và triển khai Cost Guard

- **Tại sao cần cả Rate Limit và Cost Guard:** Rate limit giới hạn *tần suất gọi* (req/phút) để chống spam/DoS, nhưng một số ít request có prompt/output rất dài vẫn có thể tiêu tốn nhiều token và làm vượt ngân sách. Cost guard bảo vệ trực tiếp *chi phí tiền thật* (USD/ngày hoặc tháng).
- **Cách triển khai trong Part 6 (`06-lab-complete/app/cost_guard.py`):**
  1. **Kiểm tra trước khi gọi LLM (`check_budget`)**: Đọc tổng chi phí đã dùng trong ngày UTC hiện tại từ khóa Redis `day14:<env>:cost:<YYYY-MM-DD>`. Nếu `spent >= settings.daily_budget_usd` thì chặn ngay bằng `HTTPException(status_code=402, detail="Daily LLM budget exceeded")`.
  2. **Ghi nhận chi phí sau khi gọi LLM (`record_cost`)**: Tính chi phí từ `input_tokens` và `output_tokens` (`PRICE_INPUT_PER_1K = 0.00015`, `PRICE_OUTPUT_PER_1K = 0.0006`), dùng Lua script nguyên tử trên Redis (`INCRBYFLOAT` + `EXPIREAT` vào thời điểm kết thúc ngày UTC) để cộng dồn chính xác giữa nhiều worker/instance.

---

## Part 5 — Scaling & Reliability

### Exercise 5.1 – 5.3: Health vs Readiness, Graceful Shutdown và Stateless Design

- **Khác biệt giữa Liveness (`GET /health`) và Readiness (`GET /ready`):**
  - `/health` chỉ kiểm tra tiến trình ứng dụng còn sống hay không (luôn trả `200` khi process chạy, kể cả khi mất kết nối Redis). Nếu `/health` trả lỗi khi Redis chết, orchestrator sẽ restart toàn bộ container agent một cách vô ích.
  - `/ready` kiểm tra khả năng phục vụ thực tế (ping Redis qua `redis_healthy()`). Khi Redis mất kết nối, `/ready` trả `503 Service Unavailable` để load balancer tạm ngừng gửi request vào instance đó cho tới khi Redis hồi phục.
- **Graceful Shutdown:** Khi nhận `SIGTERM`, ứng dụng ngừng nhận kết nối mới, chờ các request đang chạy hoàn tất trong khoảng grace period rồi mới đóng kết nối và thoát với exit code `0`.
- **Tại sao lưu state trong RAM hỏng khi scale nhiều instance:** Mỗi container/worker có vùng nhớ RAM riêng. Khi Nginx chia tải round-robin qua 3 instance, request thứ 2 của cùng một user rơi vào instance khác sẽ không thấy lịch sử hội thoại hay bộ đếm rate limit ở instance đầu, và mọi state đều mất sạch khi container restart. Chuyển toàn bộ state sang **Redis** giúp mọi instance truy cập chung một nguồn dữ liệu thống nhất.

### Exercise 5.4 – 5.5: Kết quả chạy stack 3 instance với `test_stateless.py`

Chạy `docker compose -p k5-day14-scaling up -d --build --scale agent=3` và `python test_stateless.py`:

```text
============================================================
Stateless Scaling Demo
============================================================

Session ID: 9f8eaa9d-5a1f-404d-92ef-7e4caaa41a75

Request 1: [instance-5e03cb]
  Q: What is Docker?
  A: Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!...

Request 2: [instance-ca36f2]
  Q: Why do we need containers?
  A: Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ O...

Request 3: [instance-4f9232]
  Q: What is Kubernetes?
  A: Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đ...

Request 4: [instance-5e03cb]
  Q: How does load balancing work?
  A: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận....

Request 5: [instance-ca36f2]
  Q: What is Redis used for?
  A: Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ O...

------------------------------------------------------------
Total requests: 5
Instances used: {'instance-5e03cb', 'instance-4f9232', 'instance-ca36f2'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
  [user]: What is Docker?...
  [assistant]: Container là cách đóng gói app để chạy ở mọi nơi. Build once...
  [user]: Why do we need containers?...
  [assistant]: Đây là câu trả lời từ AI agent (mock). Trong production, đây...
  [user]: What is Kubernetes?...
  [assistant]: Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đ...
  [user]: How does load balancing work?...
  [assistant]: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã đư...
  [user]: What is Redis used for?...
  [assistant]: Đây là câu trả lời từ AI agent (mock). Trong production, đây...

✅ Session history preserved across all instances via Redis!
```

**Giải thích:** 5 câu hỏi trong cùng một `session_id` được Nginx phân phối luân phiên qua cả 3 instance (`instance-5e03cb`, `instance-ca36f2`, `instance-4f9232`). Nhờ lưu session trong Redis, cuối phiên vẫn đọc lại được đầy đủ 10 message (5 cặp hỏi–đáp) theo đúng thứ tự.

---

## Part 6 — Final Project (`06-lab-complete/`)

Kết quả chạy `python check_production_ready.py` (chế độ đầy đủ có Docker trong WSL2):

```text
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

---

## AI log

- **Hỏi AI:** Hỏi cách triển khai sliding-window rate limiter và daily cost guard bằng Lua script trên Redis cho FastAPI (`06-lab-complete/app/`), cách cấu hình multi-stage `Dockerfile`, cách sửa 2 câu lỗi trong `KNOWLEDGE_BASE` (`security-02` về JWT và `scaling-03` về Kubernetes HPA), và cách cấu hình biến môi trường/port khi deploy lên Railway.
- **Nhận được:** Gợi ý cấu trúc module trong `06-lab-complete/app/`, mẫu Lua script cho rate limit/cost guard, cấu hình `Dockerfile` / `docker-compose.yml` / `railway.toml` / `render.yaml`, và 2 đoạn tài liệu bổ sung vào `KNOWLEDGE_BASE`.
- **Tự sửa và tự kiểm tra:**
  - Chạy `python check_production_ready.py` trong WSL2 với Docker Desktop tới khi đạt `PASS 12/12` (43/43 checks).
  - Deploy trực tiếp `06-lab-complete/` cùng service `Redis` lên Railway, cập nhật target port `8080` và kiểm tra 4 lệnh `curl` trên URL public `https://day14-agent-production-7ac0c80f.up.railway.app` trả đúng `200 / 200 / 401 / 200`.
  - Chạy `load_test.py`, `eval/run_eval.py` (đạt 23/23 câu đúng, 0 regression) và Locust headless 1 vs 3 instance; đối chiếu toàn bộ số liệu trong `BENCHMARK_REPORT.md` khớp với các file JSON trong `reports/` và CSV trong `benchmark-results/`.
