# Deployment Information

## Trạng thái

**Chưa triển khai cloud.** Part 6 local PASS 12/12; chưa có URL public đã xác minh. Nền tảng hiện chọn: **Railway**, thay Render theo yêu cầu người học ngày 2026-11-26.

Đã mở [Railway Dashboard](https://railway.com/dashboard); đang cần người học tự đăng nhập. Chưa tạo project/service trong bước chuyển nền tảng này.

## Cấu hình agent và Redis

| Thành phần | Thiết lập |
|---|---|
| Source | Repo cá nhân trên GitHub, nhánh main |
| Root Directory | `/06-lab-complete` |
| Builder | Dockerfile |
| Dockerfile | `Dockerfile`, tương đối với root directory |
| Start command | Theo Dockerfile; app đọc PORT |
| Healthcheck | `/health`, timeout 60 giây |
| Restart | On Failure, tối đa 3 lần |
| Redis | Service riêng cùng project, ưu tiên cùng region |
| Domain | HTTPS do Railway cấp cho agent; Redis dùng mạng nội bộ |

Giữ `railway.toml` cho checker và service legacy. Theo [tài liệu Railway](https://docs.railway.com/config-as-code), service mới không dùng được Config as Code cũ; cấu hình thực tế qua Settings hoặc Infrastructure as Code.

## Environment

- `ENVIRONMENT=production`
- `AGENT_API_KEY`: secret ngẫu nhiên riêng cho cloud; không đưa vào Git hoặc ảnh.
- `REDIS_URL`: reference đến Redis; ví dụ `${{Redis.REDIS_URL}}` nếu service tên Redis.
- `RATE_LIMIT_PER_MINUTE=10`
- `DAILY_BUDGET_USD=1.0`: ngân sách LLM mô phỏng, không phải giới hạn phí Railway.
- `PORT`: do Railway cấp.

## Các bước còn lại

1. Người học đăng nhập tại https://railway.com/dashboard. Nếu cần kết nối GitHub, chỉ cấp quyền cho repo bài lab.
2. Kiểm tra trial/credit trước khi tạo project. Nếu cần đăng ký trả phí hoặc thêm thẻ thì người học phải quyết định trước.
3. Tạo project, Redis và agent từ GitHub; cấu hình như bảng trên, đợi deployment thành công và tạo domain HTTPS.
4. Chạy `python scripts/check_public_url.py https://<domain-thuc-te>` với API key đặt riêng trong environment. Cần `/health` 200, `/ready` 200, POST `/ask` thiếu key 401 và key đúng 200. Bằng chứng thật: `reports/public-checks.json`.
5. Chụp `screenshots/dashboard.png` (hai service), `running.png` (agent đang chạy và domain), `test.png` (bốn HTTP checks). Không chụp secret.
6. Điền URL và kết quả thật vào tài liệu này và Part 3 của MISSION_ANSWERS.md, cập nhật AI log rồi commit/push.

## Chi phí và bàn giao

Chỉ dùng trial/credit hoặc mức phí được người học chấp thuận. Giữ service để chấm bài và kiểm tra Usage trước khi hết credit. Không dùng localhost/tunnel thay cho URL Railway.

Nguồn: [Monorepo](https://docs.railway.com/deployments/monorepo), [Redis](https://docs.railway.com/databases/redis), [Config as Code](https://docs.railway.com/config-as-code).
