# Hosting cost and unit economics

Goal: a monthly cost estimate at 100, 10,000 and 1,000,000 monthly active users with every
assumption visible, the cost per user, the few code changes that save the most, and the price
needed for a target gross margin. Prices change constantly: look up current pricing pages,
cite them with the date, and keep prices as inputs in `usage.json`, never as facts in prose.

## 1. Map what is billable

Read code and config: Terraform/CDK/Pulumi, serverless.yml, Dockerfile, docker-compose, k8s,
vercel.json, netlify.toml, fly.toml, render.yaml, firebase.json, supabase/config.toml, eas.json,
`.env.example`, SDK imports, and `scripts/scan_app.py` SDK list. Typical lines:

- Compute: servers, containers, serverless/edge functions (requests, duration, memory).
- Database: plan tier, compute add-ons, storage, reads/writes (Firestore bills per operation).
- Auth: per-MAU pricing past a free tier; SMS OTP per message or verification.
- File storage and **egress/bandwidth** (images and video are usually the biggest surprise).
- Third-party APIs: LLM tokens, speech, maps, email, SMS, push, search.
- Observability: error monitoring, logs (verbose logs bill by GB), session replay.
- Fixed fees: Apple Developer Program, build services, team plans, domains.
- Store and payment fees: Apple/Google commission on IAP (15-30%, depends on program and year; verify), card processing for web payments (a percentage plus a fixed fee).
- Revenue-share tools (e.g. subscription platforms charging a % of revenue past a free tier): model as a percentage of revenue, not per user.

## 2. Find per-user drivers in the code (cite file:line)

- LLM calls: model, system prompt size, user input size, output size, calls per user action, retries. Count tokens from the actual prompt strings. Look for: full chat history resent every turn, large system prompts, no caching, expensive model for simple tasks.
- Database: queries per screen, N+1 loops, polling intervals, realtime listeners on large collections, missing indexes, `select *`.
- Images/video: uploaded at full resolution, no resizing/thumbnails, no CDN or cache headers, autoplay video.
- Functions: cold-start-heavy work per request, cron jobs running every minute, background syncs.
- SMS: OTP sent on every login instead of long-lived sessions; no rate limit (also an abuse risk: SMS pumping fraud).
- Logs: request/response bodies logged in production.

## 3. Assumptions to ask for (only what code can't tell you)

Daily-active ratio (default 20% of monthly users), actions per user per day, average upload size,
share of users who pay, target margin, regions. If unknown, use defaults and list them in the report.

## 4. Build usage.json and run the model

Copy `assets/example-usage.json`, replace services with this app's, put **today's unit prices**
with source URLs, then:

```
python3 scripts/cost_model.py usage.json          # markdown table
python3 scripts/cost_model.py usage.json --json   # for further math
```

Per service: `fixed` (monthly fee, or plan steps `[[min_users, fee], ...]` to model tier jumps),
`unit`, `unit_price`, `per_user` (units per active user per month), `free_units`, `evidence`
(file:line), `source` (URL + date). Top level: `user_tiers`, `target_gross_margin`, `store_fee`,
`paying_ratio`.

Formulas (shown in the output so the founder can re-run them):
- service cost = fixed + max(0, users x per_user - free_units) x unit_price
- cost per user = total / users
- price per paying user = (total / (users x paying_ratio)) / ((1 - store_fee) x (1 - target_margin))

## 5. Recommend

- Top 3-5 savings ranked by dollars saved at 10k users, each pointing at file:line: e.g. resize images and serve through a CDN; cache this query; smaller model or prompt caching for this call; trim chat history; lower log level; batch writes; replace polling with push.
- **Cliffs**: where a plan tier jumps (managed DB compute, auth MAU past free tier, a hosting team plan), where serverless becomes more expensive than a fixed instance, where per-seat or per-MAU pricing dominates.
- Abuse limits that are also cost limits: rate-limit OTP sends, LLM calls per user per day, upload sizes.
- If pricing the product: the price for the target margin from the table, and the break-even number of paying users for fixed costs.

## Output

One-paragraph summary, the cost table from cost_model.py, assumptions list, top savings with
file:line, cliffs, pricing, sources with dates. Label it **an estimate, not a quote**.
