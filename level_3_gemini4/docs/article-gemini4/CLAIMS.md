# Claim ledger: devto-gemini4-live-adk216.md

Every measurement in the article was taken on 2026-12-11, except the model list
and the setting table (google-genai 3.9.0 directly, 2026-12-10). The evidence
files in `evidence/` record the versions each run used; `versions.lock` is what
`scripts/article_condition.sh` checks every run against. `audit_stats.py`
recomputes every statistic into `evidence/stat_audit.json`.

## ENV
- google-adk 2.16.1, 2.16.0, 2.6.3
- google-genai 3.9.0
- fastapi 0.167.0
- uvicorn 0.56.0
- websockets 17.4
