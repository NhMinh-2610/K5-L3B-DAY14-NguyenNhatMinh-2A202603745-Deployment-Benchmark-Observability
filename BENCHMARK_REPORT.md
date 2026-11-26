# Benchmark & Observability Report — Day 14

**Họ tên:** Nguyễn Nhật Minh — 2A202603745
**Ngày chạy:** 2026-11-26
**Môi trường:** Windows 11 + Debian WSL2, Python 3.13.5, RAM 8 GB, Docker Desktop

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | ≤ 500 ms | Đảm bảo 95% người dùng nhận câu trả lời nhanh ở môi trường local (ngưỡng kiểm tra của `load_test.py`). Trong stack production nhiều tầng, alert đặt ở ngưỡng > 1000 ms trong 2 phút. |
| Error rate `/ask` | ≤ 2 % | Cho phép tỷ lệ lỗi thoáng qua rất nhỏ (~1% lỗi giả lập mặc định của mock LLM) nhưng phát hiện sớm khi hệ thống suy giảm. |
| Accuracy trên golden dataset | = 100 % (23/23), 0 regression | Đảm bảo sau khi bổ sung tài liệu vào knowledge base, agent v2 trả lời đúng toàn bộ bộ câu hỏi chuẩn mà không làm hỏng các câu đã đúng trước đó. |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---:|---:|---:|---:|---:|---|
| 1 | 4.43 | 193.6 | 224.6 | 1698.8 | 1.67% | PASS |
| 10 | 34.9 | 205.8 | 314.2 | 1716.2 | 1.00% | PASS |
| 50 | 105.38 | 204.8 | 285.2 | 1713.1 | 0.33% | PASS |
| 100 | 80.71 | 307.6 | 1667.1 | 2031.4 | 1.33% | FAIL |

**Nhận xét:** RPS không tăng tuyến tính mãi theo concurrency. Từ concurrency 1 → 10 → 50, thông lượng tăng mạnh (4.43 → 34.9 → 105.38 RPS) nhờ tận dụng bất đồng bộ trong thời gian chờ I/O của mock LLM. Tuy nhiên khi lên concurrency 100, RPS giảm xuống 80.71 và p95 tăng vọt lên 1667.1 ms (vi phạm SLO ≤ 500 ms) do tranh chấp event loop/CPU trên một worker duy nhất và hàng đợi các request bị rơi vào nhánh slow call tích tụ.

### 2.2 Tail latency

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|
| 0 | 197.0 | 234.4 | 252.1 |
| 0.03 (mặc định) | 226.7 | 232.0 | 1695.6 |
| 0.1 | 373.9 | 1707.5 | 1743.9 |

**Nhận xét:** Chỉ số **p99** nhạy nhất khi tỷ lệ request chậm ở mức nhỏ (3%: `MOCK_SLOW_RATE=0.03` làm p99 nhảy từ 252.1 ms lên 1695.6 ms trong khi p95 vẫn ~232.0 ms và avg chỉ tăng ~30 ms). Khi tỷ lệ request chậm lên 10% (`0.1` > 5%), cả **p95** cũng nhảy lên 1707.5 ms nhưng average mới ở mức 373.9 ms. Vì vậy không nên đặt SLO theo average: trung bình cộng làm phẳng và che giấu nhóm 5%–1% người dùng đang phải chờ gần 1.7 giây.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---:|---:|---:|
| Accuracy | 4.35% (1/23) | 91.30% (21/23) | 100.00% (23/23) |
| Avg tokens / câu | 57.0 | 108.8 | 114.9 |
| Tổng cost (USD) | 0.000403 | 0.000758 | 0.000801 |
| Cost / câu đúng (USD) | 0.00040275 | 0.00003607 | 0.00003485 |
| Quality gate | FAIL | PASS | PASS |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn` (hoặc `exp`), `chữ ký` (hoặc `sign`) | Thêm entry `(["jwt", "json web token", "bearer"], ...)` vào `KNOWLEDGE_BASE` trong `utils/mock_llm.py` giải thích cơ chế JWT, xác minh chữ ký và thời hạn token. |
| `scaling-03` | `cpu` (hoặc `memory` / `metric`), `pod` (hoặc `replica`), `tự động` (hoặc `auto`) | Thêm entry `(["hpa", "kubernetes", "autoscal"], ...)` vào `KNOWLEDGE_BASE` trong `utils/mock_llm.py` mô tả Kubernetes HPA tự động scale số pod theo CPU, memory hoặc custom metrics. |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**

Agent v1 không dùng RAG nên tốn ít token hơn (57.0 tokens/câu, tổng cost 0.000403 USD) nhưng trả lời chung chung, chỉ đúng 1/23 câu (4.35%). Agent v2 (sau khi sửa KB) chèn thêm ngữ cảnh truy xuất được nên số token trung bình tăng khoảng 2 lần (114.9 tokens/câu, tổng cost 0.000801 USD) và thêm bước retrieval, đổi lại accuracy đạt 100% (23/23). Xét theo **cost / câu đúng**, v2 rẻ hơn hơn 11 lần so với v1 (0.00003485 USD so với 0.00040275 USD).

---

## 4. Observability stack (production)

### 4.1 Screenshot

- [x] Dashboard Grafana khi đang có tải (thấy rõ Golden Signals): `screenshots/grafana-dashboard.png`
- [x] Một trace chậm trong Jaeger (thấy span nào chiếm thời gian): `screenshots/jaeger-slow-trace.png`
- [x] Một trace lỗi trong Jaeger (có event `exception`): `screenshots/jaeger-error-trace.png`
- [x] Trang Alerts của Prometheus với ít nhất 2 alert đang **firing**: `screenshots/prometheus-alert-firing.png`

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | ~130.3 giây (cửa sổ `rate[1m]` + `for: 1m`) | Error rate (5xx) |
| B | `MOCK_SLOW_RATE=0.3` (kèm giữ error rate từ A để chụp 2 alert cùng firing) | `AgentHighLatencyP95`, `AgentHighErrorRate` | ~172.1 giây (cửa sổ `rate[1m]` + `for: 2m`) | Latency p50 / p95 / p99 |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` | ~173.2 giây (cửa sổ `rate[5m]` + `for: 2m`) | Cost burn rate ($/hour) |
| D | `docker pause` 1 instance | `AgentInstanceDown` | ~35.9 giây (`for: 30s` khi `up == 0`) | RPS by instance / Target up |
| E | `AGENT_VERSION=v1` | Không có alert nào firing | Quan sát ~148.5 giây vẫn không firing | Không panel hạ tầng nào báo lỗi (accuracy tụt xuống 4.35%) |

**Trả lời câu hỏi quan sát Dashboard (Exercise 7.4):**
- Trong snapshot có tải (thí nghiệm B), **p95 latency** đạt `1.923 s` trong khi **average latency** chỉ `0.637 s`, chứng tỏ một nhóm request rơi vào nhánh slow call kéo đuôi phân phối lên cao.
- Lưu lượng giữa 2 replica phân bổ đồng đều qua Nginx round-robin: `172.18.0.6:8000` nhận `6.54 req/s` và `172.18.0.5:8000` nhận `6.45 req/s`.
- **Input tokens/s lớn hơn output tokens/s** vì ở bản v2 (RAG), mỗi request gửi kèm cả system prompt và đoạn tài liệu truy xuất từ knowledge base vào phần input, dài hơn câu trả lời ngắn do mock LLM sinh ra.
- **`GET http://localhost:8080/metrics` bị Nginx chặn (trả 404)** vì endpoint `/metrics` làm lộ thông tin vận hành nội bộ (cấu trúc route, tốc độ xử lý, chi phí, tên model); Prometheus chỉ scrape trực tiếp các container `agent:8000/metrics` bên trong mạng Docker nội bộ.

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

Các alert hạ tầng chỉ theo dõi HTTP 5xx, latency, `up` và tốc độ đốt tiền, trong khi `AGENT_VERSION=v1` vẫn trả HTTP 200 rất nhanh và rẻ nhưng nội dung sai (accuracy chỉ 4.35%). Để phát hiện trong production cần:
1. Chạy **quality gate (`run_eval.py`) trong CI/CD** trước khi deploy để chặn bản build có accuracy thấp.
2. Chạy **online eval / synthetic canary** định kỳ gửi các câu hỏi chuẩn tới production hoặc chấm điểm mẫu hội thoại thực tế bằng LLM-as-a-judge và xuất metric chất lượng (ví dụ `agent_eval_accuracy`) sang Prometheus để đặt alert.

### 4.3 Debug bằng trace

Chọn 1 trace chậm nhất tìm được:

- `trace_id`: `77073dfc6eebc6bacf07e44b0a943209`
- Tổng thời gian: `1845.51` ms
- Span chiếm nhiều thời gian nhất: `chat mock-llm-small` (`1666.49` ms, `90.3%` tổng thời gian; phần `retrieve_context` chỉ chiếm khoảng ~178 ms)
- Dòng log tương ứng (grep theo `trace_id`):

```json
{"ts": "2026-11-26T08:49:08.510467+00:00", "level": "INFO", "service": "observable-agent", "instance": "80b4f29614ce", "event": "llm_call", "trace_id": "77073dfc6eebc6bacf07e44b0a943209", "span_id": "6a4c5560c22c9e12", "request_id": "3b3f1ef1fcb1", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 73, "output_tokens": 35, "cost_usd": 3.2e-05, "llm_ms": 1666.1}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---:|---:|---:|---:|---:|
| 1 | 61.34 | 210 | 1200 | 2400 | 64/7298 (0.88%) |
| 3 | 53.69 | 210 | 2600 | 5400 | 57/6296 (0.91%) |

**Giải thích kết quả:** Khi scale từ 1 lên 3 instance trên cùng một máy host WSL2 (chạy đồng thời Nginx, Prometheus, Grafana, Jaeger, Locust), p50 giữ nguyên ở `210 ms` nhưng p95 tăng từ `1200 ms` lên `2600 ms` và RPS giảm nhẹ từ `61.34` xuống `53.69`. Nguyên nhân:
1. Thời gian chờ chính của mỗi request nằm ở bước gọi LLM (`asyncio.sleep` mô phỏng I/O network tới LLM provider), nên thêm replica HTTP không rút ngắn được latency của bản thân lệnh gọi LLM.
2. Trên cùng một máy local, chạy 3 container agent (mỗi container giới hạn `0.5 CPU`, cộng với tải từ Locust và observability stack) làm tăng tranh chấp CPU và chi phí điều phối qua Nginx/OpenTelemetry exporter, khiến đuôi p95/p99 kéo dài hơn.

---

## 6. Kết luận

- 3 điều học được về benchmark & observability:
  1. **Không dùng average cho SLO latency**: phải theo dõi p95/p99 vì average che khuất trải nghiệm của nhóm request rơi vào tail latency.
  2. **Đánh giá AI agent phải kết hợp hiệu năng, chi phí và chất lượng**: metric hạ tầng xanh (HTTP 200, latency thấp) không đảm bảo câu trả lời đúng; chỉ số `cost / câu đúng` phản ánh hiệu quả thực tế tốt hơn `cost / câu`.
  3. **Kết hợp 3 trụ cột Metrics – Traces – Logs qua `trace_id`**: Prometheus/Grafana cho biết *khi nào* hệ thống bất thường, Jaeger chỉ ra *span nào* gây nghẽn (`chat mock-llm-small`), và structured log JSON cung cấp chi tiết ngữ cảnh của chính request đó.
- Nếu đưa agent này lên production thật, em sẽ thêm các metric / alert:
  1. Metric và alert ở tầng **API Gateway / Nginx** (tỷ lệ lỗi `502/504 Gateway Timeout`, upstream latency) để phát hiện lỗi ngay cả khi request không tới được container agent.
  2. Metric **tỷ lệ bị chặn bởi Rate Limit (HTTP 429) và Cost Guard (HTTP 402)** để phát hiện sớm lưu lượng bất thường hoặc nguy cơ cạn ngân sách.
  3. Metric **đánh giá chất lượng định kỳ (`agent_eval_accuracy`)** từ canary/online evaluation để cảnh báo khi chất lượng câu trả lời suy giảm.
