# Deployment Information

## Public URL
https://day14-agent-production-7ac0c80f.up.railway.app

## Platform
Railway (Project: `discerning-passion` · Environment: `production` · Services: `day14-agent` + `Redis`)

## Test Commands

### CP6 Self-Check (HTTP Status Codes)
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
# Expected: {"status":"ok"}

curl https://day14-agent-production-7ac0c80f.up.railway.app/ready
# Expected: {"ready":true}
```

### API Test (with authentication)
```bash
curl -X POST https://day14-agent-production-7ac0c80f.up.railway.app/ask \
  -H "X-API-Key: YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "question": "Hello"}'
```

## Environment Variables Set
- `PORT` (8080, injected by Railway)
- `ENVIRONMENT` (`production`)
- `REDIS_URL` (`${{Redis.REDIS_URL}}`)
- `AGENT_API_KEY` (secret configured on Railway)
- `RATE_LIMIT_PER_MINUTE` (`10`)
- `DAILY_BUDGET_USD` (`1.0`)

## Screenshots
- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
