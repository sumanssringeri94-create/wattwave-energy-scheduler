# WattWave Handover Guide

## 1. How to Run Locally

```powershell
cd d:\wattwave
.\.venv\Scripts\python.exe scripts\demo_reset.py
.\.venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/` in your browser.
*(Note: A live server instance may also be running on `http://127.0.0.1:8088/` from the final acceptance check.)*

## 2. Demo Credentials & Environment
- **Demo Operator Key (`X-API-Key`):** `demo-operator-key` (pre-filled in the top bar for local testing; override via `OPERATOR_KEY` in `.env`).
- **Database path:** `wattwave.db` (override via `DB_PATH` in `.env`).
- **Reminder:** All traffic, signal, power, and latency data is **SIMULATED**.

## 3. Verified Results Table (`DEFAULTS`, 96 × 15-min slots)

| Scenario | Strategy | Energy (kWh/day) | Saving vs Always-On | QoS Breach Slots (of 96) | Sleep AP-Hours |
|---|---|---:|---:|---:|---:|
| Normal | `always_on` | 2.498 | 0.0% | 0 | 0.0 |
| Normal | `night_timer` | 1.992 | 20.3% | 32 | 48.0 |
| Normal | `smart` | 1.557 | 37.7% | 0 | 60.0 |
| Exam-night surge | `always_on` | 2.518 | 0.0% | 0 | 0.0 |
| Exam-night surge | `night_timer` | 2.011 | 20.1% | 32 | 48.0 |
| Exam-night surge | `smart` | 1.752 | 30.4% | 1 (`19:00`) | 50.0 |

## 4. What Was Skipped / Changed
- **Phase 7 (PowerPoint deck / `scripts/make_ppt.py` & slide screenshots):** Skipped per updated user instructions to prioritize the working prototype and polished UI.
- **Phase 8 (`wattwave_submission.zip`):** Skipped per updated user instructions.
- **Cloud Deployment:** Skipped (optional; local server is the verified runtime).
- **GitHub Push (`git push -u origin main`):** Blocked in non-interactive execution (`gh` CLI not installed and no cached GitHub credentials for `https://github.com/sumanssringeri94-create/wattwave-energy-scheduler.git`). All commits are ready locally on branch `main`.

## 5. Manual Steps Required by the Team
1. **Push local commits to GitHub:**
   Open PowerShell in `d:\wattwave` (where Git Credential Manager can prompt for your GitHub login or PAT) and run:
   ```powershell
   git branch -M main
   git push -u origin main
   git ls-remote origin
   ```
2. **Confirm SDG Track:** Verify **SDG 7 (Affordable and Clean Energy)** is the track you want listed on your event submission form.
3. **Production Key (if deploying):** Copy `.env.example` to `.env` and set a strong non-default `OPERATOR_KEY` before exposing the server outside `127.0.0.1`. Note that ephemeral free cloud hosts may reset `wattwave.db` on container restart.
