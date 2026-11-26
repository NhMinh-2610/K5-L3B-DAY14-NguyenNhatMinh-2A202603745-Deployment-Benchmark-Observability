# Deployment Information

## Public URL

https://day14-agent-production-7ac0c80f.up.railway.app

## Platform

Railway (Project: `discerning-passion` · Environment: `production` · Region: `us-east4 / iad`)

## Trạng thái

**Đã triển khai và xác minh trên Railway.** Cả hai service `day14-agent` và `Redis` đều ở trạng thái `SUCCESS / RUNNING`. Bốn kiểm tra HTTP theo CP6 (`/health` → 200, `/ready` → 200, `POST /ask` không có key → 401, `POST /ask` có key → 200) đã vượt qua và được ghi nhận tại [public-checks.json](reports/public-checks.json) cùng [railway-deployment.json](reports/railway-deployment.json).

## Cấu hình agent và Redis

| Thành phần | Thiết lập |
|---|---|
| Source | Upload agent Part 6 (`06-lab-complete --path-as-root`) bằng Railway CLI; mã đối chiếu trên GitHub/main |
| Service Agent | `day14-agent` (`1b1795d2-7f37-4d41-b77e-2fb1cd714edd`) |
| Service Redis | `Redis` (`66df6156-54f1-4c5b-b1f7-5e6837b711ba`, image `redis:8.2`, volume `/data` 500 MB) |
| Builder | `DOCKERFILE` (`/Dockerfile`) |
| Start command | Theo Dockerfile; Uvicorn lắng nghe `PORT=8080` do Railway cấp |
| Healthcheck | `/health`, timeout 60 giây |
| Restart | `ON_FAILURE`, tối đa 3 lần |
| Domain | `https://day14-agent-production-7ac0c80f.up.railway.app` (target port `8080`); Redis dùng mạng nội bộ `redis.railway.internal:6379` |

Giữ `railway.toml` cho checker và service legacy. Theo [tài liệu Railway](https://docs.railway.com/config-as-code), service mới cấu hình healthcheck và restart policy trực tiếp qua Settings / GraphQL API (`serviceInstanceUpdate`).

## Test Commands

### 4 lệnh tự kiểm CP6 (chỉ in mã HTTP, không lộ key)

```bash
BASE="https://day14-agent-production-7ac0c80f.up.railway.app"
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"     # 200
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"      # 200
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -d '{"question":"Hello"}'   # 401
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" -d '{"question":"Hello"}'   # 200
```

### Health & Readiness Check

```bash
curl https://day14-agent-production-7ac0c80f.up.railway.app/health
# {"status":"ok"}

curl https://day14-agent-production-7ac0c80f.up.railway.app/ready
# {"ready":true}
```

### API Test (with authentication)

```bash
curl -X POST https://day14-agent-production-7ac0c80f.up.railway.app/ask \
  -H "X-API-Key: $AGENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "question": "Hello"}'
```

## Environment Variables Set

- `ENVIRONMENT=production`
- `AGENT_API_KEY`: secret ngẫu nhiên đặt riêng trên Railway (không đưa vào Git hoặc ảnh chụp)
- `REDIS_URL=${{Redis.REDIS_URL}}`
- `RATE_LIMIT_PER_MINUTE=10`
- `DAILY_BUDGET_USD=1.0`
- `PORT=8080` (do Railway cấp tự động)

## Screenshots

- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)

Nguồn: [Monorepo](https://docs.railway.com/deployments/monorepo), [Redis](https://docs.railway.com/databases/redis), [Config as Code](https://docs.railway.com/config-as-code).
