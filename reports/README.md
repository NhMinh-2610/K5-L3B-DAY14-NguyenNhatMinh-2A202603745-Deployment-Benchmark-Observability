# Bằng chứng thực thi

- `production-readiness.txt`: checker đầy đủ với Docker, PASS 12/12 và 43/43 checks. `production-static-final.txt` chỉ kiểm tra tĩnh; không thay thế kết quả đầy đủ.
- `final-stack.json`: kiểm tra Compose Part 6, xác thực/input và tình huống Redis ngừng hoạt động.
- `lesson-checks.json`, `gateway-http.txt`, `docker-lesson.json`, `scaling-stateless.txt`: kết quả thực Part 1, 2, 4, 5.
- `eval_*.json`, `load_*.json`: baseline và kết quả sau sửa knowledge base. Số liệu trong `../BENCHMARK_REPORT.md` lấy trực tiếp từ đây.
- `observability/A-*` đến `E-*`: snapshot Prometheus và timeline thí nghiệm; `slow-trace.json`, `error-trace.json`, `trace-matched-logs.jsonl` nối trace với log.
- CSV scaling cuối nằm ở `../benchmark-results/` và bản gốc trong `06-lab-complete/benchmark-observability/production/benchmark-results/`. `observability/scale-N-instances.json` ghi số instance, thời lượng CSV và chênh lệch với console cuối do Locust ghi theo chu kỳ.
- `observability/scale-N-gateway.json` và `scale-final-resources.json`: log gateway đúng cửa sổ đo cuối, tài nguyên sau lượt 3 instance.
- `observability/invalid-scale-compose-dependencies/`: lượt đo đầu bị Compose đưa cả hai về 2 instance, không dùng để so sánh.
- `observability/scale-bind-io-diagnostic/`: cặp có CSV lượt 1 chỉ lưu khoảng 40 giây, không dùng trong bảng cuối. Các file `scale-3-errors.json`, `scale-3-cgroups.json` và `scaling-nginx-diagnostic.txt` ngoài thư mục này cũng thuộc chặng chẩn đoán trước lượt cuối.
- `final-audit.json`: kiểm tra cú pháp Python, tính nguyên vẹn đầu vào được bảo vệ, ảnh và việc không đưa API key local vào tập file có thể commit.

Không có bằng chứng deploy cloud trong thư mục này cho tới khi có URL Render đã kiểm tra. Không suy ra đã deploy chỉ từ tiêu chí cấu hình của checker.
