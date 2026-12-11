# Architectural & Build Decisions

This log records autonomous design and implementation choices made while executing `BUILD_INSTRUCTIONS.md`.

- **Python Virtual Environment**: Created at `.venv` using the system Python 3.13 interpreter.
- **Database Schema & Types**: Used SQLite with `WAL` mode disabled (standard rollback journal) or standard connection with `PRAGMA foreign_keys = ON;` on every connection so single-file `.db` copies/reopens are self-contained and portable.
- **API & Validation**: Used Pydantic v2 `ConfigDict(extra="forbid")` on request models to reject unknown fields with 422.
- **Operator Key**: Read `OPERATOR_KEY` from `os.environ` (loading `.env` if present via simple parser or environment, defaulting to `demo-operator-key` for local use).
- **Frontend Styling**: Clean responsive light/dark-friendly engineering dashboard (high-contrast slate & emerald/amber/red palette) suitable for both a 1080p projector and a 390 px mobile viewport.
