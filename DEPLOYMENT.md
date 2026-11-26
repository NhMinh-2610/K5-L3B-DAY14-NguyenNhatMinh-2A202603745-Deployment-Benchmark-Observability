# Deployment Information

## Trạng thái

**Chưa triển khai cloud.** Part 6 local đã PASS 12/12; chưa có URL public đã xác minh.

Nền tảng chọn: **Render**. Cấu hình: `06-lab-complete/render.yaml`, web service Docker và Key Value (Redis-compatible) cùng region Singapore, plan Free. Blueprint tự nối `REDIS_URL` và tạo `AGENT_API_KEY`; không ghi secret vào Git.

## Bước còn lại

1. Người học đã yêu cầu commit/push bản lab lên `origin/main` ngày 2026-11-26. Sau khi push thành công, dùng source trên nhánh này để Render triển khai.
2. Người học tự đăng nhập Render; tạo Blueprint từ repo, chỉ định `06-lab-complete/render.yaml`, xác nhận cả web và Key Value dùng Free trước khi tạo.
3. Sau deploy, kiểm tra `/health` 200, `/ready` 200, POST `/ask` không key 401 và có key 200.
4. Điền URL và kết quả thực; lưu ba ảnh dashboard.png, running.png, test.png trong screenshots/.

## Environment

`ENVIRONMENT`, `PORT` do platform cấp, `AGENT_API_KEY`, `REDIS_URL`, `RATE_LIMIT_PER_MINUTE`, `DAILY_BUDGET_USD`.

## Lưu ý cấu hình

Không dùng URL localhost/tunnel làm bằng chứng deploy Render. Free tier có giới hạn và Key Value Free không bảo đảm persistence khi datastore restart; Redis state vẫn được chia sẻ giữa các worker khi datastore còn hoạt động. Chỉ dùng cho lab.

Tài liệu chính thức: [Blueprint](https://render.com/docs/blueprint-spec), [Free instances](https://render.com/docs/free).
