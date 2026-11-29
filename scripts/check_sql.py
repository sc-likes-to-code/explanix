"""Parse every SQL file under database/ with the real PostgreSQL parser (pglast).

This validates syntax only — it does not execute the migrations. Apply them to
a Supabase project (or `supabase db reset` locally) to validate semantics.

    python scripts/check_sql.py
"""

from __future__ import annotations

import sys
from pathlib import Path

try:
    import pglast
except ImportError:  # pragma: no cover
    sys.exit("pglast is not installed: pip install -r backend/requirements-dev.txt")

ROOT = Path(__file__).resolve().parent.parent / "database"


def main() -> int:
    files = sorted(ROOT.rglob("*.sql"))
    if not files:
        print("no SQL files found")
        return 1
    failed = 0
    for path in files:
        try:
            statements = pglast.parse_sql(path.read_text(encoding="utf-8"))
        except pglast.parser.ParseError as exc:
            failed += 1
            print(f"FAIL {path.relative_to(ROOT.parent)}: {exc}")
        else:
            print(f"ok   {path.relative_to(ROOT.parent)} ({len(statements)} statements)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
