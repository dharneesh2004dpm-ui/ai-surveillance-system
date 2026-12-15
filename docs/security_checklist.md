# Security & Privacy Review Checklist (V1)
- [x] Secrets stored in .env and excluded via .gitignore
- [x] Camera URLs sanitized in logs and write-only in API
- [x] JWT auth + Admin-only Arm/Disarm + Engine Service Token
- [x] Protected media endpoint with auth and HTTP 206 Range
- [x] No facial recognition or biometric storage