"""Reset the WattWave SQLite database and seed one Normal and one Exam-night surge run."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import db, engine  # noqa: E402
from backend.main import _load_dotenv  # noqa: E402


def main() -> None:
    _load_dotenv(ROOT / ".env")
    db_path = os.environ.get("DB_PATH", str(ROOT / "wattwave.db"))
    db.init_db(db_path)
    db.clear_db(db_path)

    for name, surge in [("Normal day", False), ("Exam-night surge", True)]:
        sims = [
            engine.simulate(strategy, surge=surge, cfg=engine.DEFAULTS)
            for strategy in ("always_on", "night_timer", "smart")
        ]
        run_id = db.save_run(db_path, name, surge, engine.DEFAULTS, sims)
        run = db.get_run(db_path, run_id)
        smart = next(r for r in run["results"] if r["strategy"] == "smart")
        print(
            f"Seeded run #{run_id}: {name} (surge={surge}) -> "
            f"smart={smart['energy_kwh']:.3f} kWh, saving={smart['saving_pct']:.1f}%, "
            f"breaches={smart['violation_slots']}"
        )


if __name__ == "__main__":
    main()
