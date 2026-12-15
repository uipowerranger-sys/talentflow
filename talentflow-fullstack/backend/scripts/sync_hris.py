"""Pull employees from the configured HR system. Run on a schedule, e.g. a Render cron job:

    python -m scripts.sync_hris
"""

import sys

from app import connectors
from app.core.database import SessionLocal


def main() -> int:
    if not connectors.configured():
        print("No HR-system connector is configured; set HRIS_PROVIDER and its credentials.")
        return 0
    with SessionLocal() as db:
        result = connectors.run_sync(db)
    print(f"HR-system sync {result['status']}: {result['summary'] or result['message']}")
    return 0 if result["status"] == "succeeded" else 1


if __name__ == "__main__":
    sys.exit(main())
