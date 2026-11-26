# Benchmark & Observability Report — Day 14

**Họ tên:** Nguyễn Nhật Minh — 2A202603745

**Ngày chạy:** 2026-11-26 (GMT+7)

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
| 1 | 4.43 | 193.6 | 224.6 | 1698.8 | 1.67% | PASS |
| 10 | 34.9 | 205.8 | 314.2 | 1716.2 | 1.00% | PASS |
| 50 | 105.38 | 204.8 | 285.2 | 1713.1 | 0.33% | PASS |
| 100 | 80.71 | 307.6 | 1667.1 | 2031.4 | 1.33% | FAIL |

RPS không tăng tuyến tính: concurrency tăng thêm phần chờ, tranh chấp CPU/event loop và ảnh hưởng request chậm. Không kết luận bottleneck từ concurrency đơn lẻ; cần đối chiếu latency từng span và tài nguyên.

### 2.2 Tail latency

| MOCK_SLOW_RATE | avg ms | p95 ms | p99 ms |
|---|---:|---:|---:|
| 0 | 197.0 | 234.4 | 252.1 |
| 0.03 | 226.7 | 232.0 | 1695.6 |
| 0.1 | 373.9 | 1707.5 | 1743.9 |

p99 nhạy với các request chậm hiếm gặp; khi tỷ lệ chậm vượt 5%, p95 cũng tăng rõ. Average làm loãng tác động của nhóm này. Không suy diễn mọi khác biệt p95 đều do chỉnh slow rate vì mock ngẫu nhiên và tải máy có biến động.

## 3. Chất lượng

| Phiên bản | Đúng/tổng | Accuracy | Avg tokens/câu | Cost USD | Cost/câu đúng USD | Gate |
|---|---|---:|---:|---:|---:|---|
| v1 | 1/23 | 4.35% | 57.0 | 0.000403 | 0.00040275 | FAIL |
| v2 | 21/23 | 91.30% | 108.8 | 0.000758 | 0.00003607 | PASS |
| v2_fixed | 23/23 | 100.00% | 114.9 | 0.000801 | 0.00003485 | PASS |

Hai lỗi baseline: `security-02` thiếu token/hết hạn/chữ ký; `scaling-03` thiếu CPU/memory/custom metrics. Bổ sung hai tài liệu JWT/HPA vào KNOWLEDGE_BASE và restart v2. Eval cuối dùng `--min-accuracy 1.0 --baseline reports/eval_v2.json`; 2 câu cải thiện, 0 regression. Cost là mô phỏng theo token ước lượng, không phát sinh phí LLM thật.

CI chạy agent v2, tắt fault ngẫu nhiên để quality gate ổn định, fail nếu accuracy <85%. Bản cuối nộp bài vẫn yêu cầu 100%. SLO hiệu năng FAIL được giữ làm bằng chứng và phân tích, không sửa số đo.

## 4. Observability

- [x] Grafana đang có tải: `screenshots/grafana-dashboard.png`
- [x] Trace chậm: `screenshots/jaeger-slow-trace.png`
- [x] Trace lỗi: `screenshots/jaeger-error-trace.png`
- [x] Ít nhất hai alert cùng firing: `screenshots/prometheus-alert-firing.png`

### 4.1 Thí nghiệm fault injection

| Thí nghiệm | Thiết lập | Kết quả / thời gian đo thật | Panel phản ánh |
|---|---|---|---|
| A | MOCK_ERROR_RATE=0.2 | AgentHighErrorRate; 130.26 giây | Error rate |
| B | MOCK_SLOW_RATE=0.3, giữ error=0.2 từ A để chụp hai alert | AgentHighErrorRate, AgentHighLatencyP95; 172.14 giây | Latency p95 và Error rate |
| C | LLM_MODEL=mock-llm-large | LLMCostBurnRateHigh; 173.15 giây | Cost burn rate |
| D | pause 1/2 instance, sau đo unpause | AgentInstanceDown; 35.87 giây | RPS theo instance / target up |
| E | AGENT_VERSION=v1 | Accuracy 4.35%; firing quan sát: []; cửa sổ 148.49 giây | Cần quality metric riêng |

A/B/C tính từ lúc áp dụng cấu hình; D tính từ lúc pause. Timeline API được lưu trong `reports/observability/`. Lỗi chất lượng cần eval định kỳ/canary hoặc quality metric; latency và HTTP status tốt không bảo đảm câu trả lời đúng. `docker pause` giữ target trong DNS; `stop` có thể làm target biến mất nên không còn series `up == 0`. Lỗi 504 ở Nginx có thể không xuất hiện trong counter 5xx của agent; cần quan sát cả tầng gateway.

Snapshot B: p95=1.923 giây; avg=0.637 giây. p95 lớn hơn average cho thấy nhóm request bị chậm đáng kể. Traffic: 172.18.0.6:8000: 6.54 req/s, 172.18.0.5:8000: 6.45 req/s; hai instance nhận tải gần đều trong snapshot này. Chi tiết và tokens: [B-metrics.json](reports/observability/B-metrics.json). Input context/system prompt của RAG có thể dài hơn câu trả lời nên input tokens/s thường cao hơn output. Nginx chặn `/metrics` bằng 404 để tránh lộ thông tin nội bộ; Prometheus scrape trực tiếp agent trong mạng nội bộ.

### 4.2 Debug trace

Trace `77073dfc6eebc6bacf07e44b0a943209` dài 1845.51 ms. Span công việc chậm nhất `chat mock-llm-small`: 1666.49 ms (90.3% tổng thời gian). JSON trace và log cùng trace_id ở `reports/observability/slow-trace.json` và `trace-matched-logs.jsonl`.

```json
{"ts": "2026-11-26T08:49:08.510467+00:00", "level": "INFO", "service": "observable-agent", "instance": "80b4f29614ce", "event": "llm_call", "trace_id": "77073dfc6eebc6bacf07e44b0a943209", "span_id": "6a4c5560c22c9e12", "request_id": "3b3f1ef1fcb1", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 73, "output_tokens": 35, "cost_usd": 3.2e-05, "llm_ms": 1666.1}
```

## 5. Scaling — Locust headless, 100 users, spawn rate 10, 2 phút

| Instance | RPS | p50 ms | p95 ms | p99 ms | Failures |
|---|---:|---:|---:|---:|---:|
| 1 | 61.34 | 210 | 1200 | 2400 | 64/7298 (0.88%) |
| 3 | 53.69 | 210 | 2600 | 5400 | 57/6296 (0.91%) |

Số liệu lấy dòng Aggregated (/ask và /health). Mỗi phép đo chỉ có một tải 100 user, đã dừng tải chaos 30 user. Dùng `docker compose run --no-deps` để Locust không tự đưa agent về deploy.replicas=2. CSV ghi trong Docker volume Linux rồi copy sau khi process thoát. Kiểm tra đúng replica, container không đổi và CSV bao phủ gần đủ 120 giây. Locust xuất CSV định kỳ, nên request hoàn tất lúc shutdown có thể chỉ có trong console cuối; chênh lệch được ghi rõ, không sửa CSV. Xem `reports/observability/scale-1-instances.json` và `scale-3-instances.json`.

Hai cặp đo trước được giữ riêng: `invalid-scale-compose-dependencies/` bị sai số replica; `scale-bind-io-diagnostic/` có CSV lượt 1 dừng ở giây 40 dù console chạy đủ 2 phút. Không dùng chúng trong bảng cuối và không xoá các kết quả lỗi.

Lượt 1: CSV 7298 request / 64 lỗi, khoảng 118.97 giây; console cuối 7314 request / 64 lỗi. Exit code 1 của Locust phản ánh có request lỗi; không bỏ qua khi phân tích.

Lượt 3: CSV 6296 request / 57 lỗi, khoảng 117.26 giây; console cuối 6327 request / 57 lỗi. Exit code 1 của Locust phản ánh có request lỗi; không bỏ qua khi phân tích.

Từ 1 lên 3 instance: RPS thay đổi 0.88 lần; p95 từ 1200 lên 2600 ms. Đây là hai lượt tuần tự trên cùng máy, chưa đủ để suy ra năng lực production hay quan hệ nhân quả duy nhất. Scale HTTP không xoá thời gian chờ LLM; còn có CPU quota, gateway và tải từ stack quan sát.

Nginx trong đúng cửa sổ đo 1 instance: upstream timed out=0, connect() failed=0, no live upstreams=0, upstream prematurely closed=0. Nguồn: [scale-1-gateway.json](reports/observability/scale-1-gateway.json).

Nginx trong đúng cửa sổ đo 3 instance: upstream timed out=0, connect() failed=0, no live upstreams=0, upstream prematurely closed=0. Nguồn: [scale-3-gateway.json](reports/observability/scale-3-gateway.json).

Mỗi agent giới hạn 0.5 CPU / 256 MiB; snapshot sau lượt cuối ghi lại CPU throttling kể từ khi container tạo, trạng thái OOM và restart trong [scale-final-resources.json](reports/observability/scale-final-resources.json). Đây là bằng chứng cần đối chiếu khi điều tra giới hạn CPU, chưa phải phép đo cô lập để khẳng định nguyên nhân duy nhất.

Hai lượt cuối chỉ ghi lỗi mock 503, không có gateway 502/504 trong log Locust. Lượt chẩn đoán trước có timeout và `no live upstreams`, được giữ tại [scale-3-errors.json](reports/observability/scale-3-errors.json). Timeout có thể làm Nginx tạm loại backend theo `max_fails`/`fail_timeout`; timeout đọc đang là 10 giây. Đây là suy luận phù hợp với log chẩn đoán, theo [tài liệu upstream](https://nginx.org/en/docs/http/ngx_http_upstream_module.html) và [proxy](https://nginx.org/en/docs/http/ngx_http_proxy_module.html). Chưa đủ bằng chứng quy lỗi đó riêng cho bind mount hay CPU.

## 6. Kết luận

1. Phải đo cả tail latency và chất lượng, không chỉ average/RPS.
2. Trace và log cùng trace_id giúp chỉ ra bước chậm; metric chỉ cho biết xu hướng tổng hợp.
3. Alert cần điều kiện kéo dài đủ `for`; lỗi chất lượng có thể không làm alert hạ tầng firing.

Nếu vận hành thật: thêm đo lỗi ở Nginx/synthetic check ngoài hệ thống, quality eval định kỳ, theo dõi ngân sách thực và bảo vệ dữ liệu quan sát. Toàn bộ số đo có nguồn JSON/CSV; phần chưa có bằng chứng được giữ trạng thái chưa hoàn thành.
