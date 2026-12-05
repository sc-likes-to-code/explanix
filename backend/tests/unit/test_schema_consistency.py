"""The Pydantic records and enums agree with the SQL migrations.

The in-memory repository accepts anything, so a field without a column, or an
enum value a CHECK constraint rejects, would only fail against a real
Supabase database. This test parses the migrations (pglast, the real
PostgreSQL parser) and compares them with the code, offline.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pglast = pytest.importorskip("pglast")

from app.models.records import (  # noqa: E402
    InterventionEventRecord,
    MasteryRecord,
    MessageRecord,
    MisconceptionRecord,
    PreferencesRecord,
    RecallEpisodeRecord,
    SessionConceptRecord,
    SessionEventRecord,
    SessionRecord,
    UserRecord,
)
from app.schemas.enums import (  # noqa: E402
    ConceptOutcome,
    ConsentDecision,
    ConsentSource,
    InterventionState,
    MessageRole,
    RecallSignalKind,
    SessionStatus,
)

MIGRATIONS = Path(__file__).resolve().parents[3] / "database" / "migrations"

TABLES = {
    "users": UserRecord,
    "user_preferences": PreferencesRecord,
    "learning_sessions": SessionRecord,
    "session_concepts": SessionConceptRecord,
    "recall_episodes": RecallEpisodeRecord,
    "intervention_events": InterventionEventRecord,
    "misconceptions": MisconceptionRecord,
    "mastery_records": MasteryRecord,
    "conversation_messages": MessageRecord,
    "session_events": SessionEventRecord,
}


def _sql() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(MIGRATIONS.glob("*.sql")))


def _columns() -> dict[str, set[str]]:
    from pglast import ast

    columns: dict[str, set[str]] = {}
    for raw in pglast.parse_sql(_sql()):
        stmt = raw.stmt
        if isinstance(stmt, ast.CreateStmt):
            cols = columns.setdefault(stmt.relation.relname, set())
            cols.update(e.colname for e in stmt.tableElts or () if isinstance(e, ast.ColumnDef))
        elif isinstance(stmt, ast.AlterTableStmt):
            cols = columns.setdefault(stmt.relation.relname, set())
            for cmd in stmt.cmds:
                if isinstance(cmd.def_, ast.ColumnDef):
                    cols.add(cmd.def_.colname)
    return columns


def _check_values(table: str, column: str) -> set[str]:
    """Values allowed by a ``check (column in (...))`` constraint in ``table``."""
    body = re.search(rf"create table public\.{table} \((.*?)\n\);", _sql(), re.S)
    assert body, f"table {table} not found"
    match = re.search(rf"check \({column} in \((.*?)\)\)", body.group(1), re.S)
    assert match, f"no IN-list CHECK for {table}.{column}"
    return set(re.findall(r"'([^']*)'", match.group(1)))


@pytest.mark.parametrize("table", sorted(TABLES))
def test_every_record_field_has_a_column(table):
    # Repositories write model_dump() of the whole record, so every field must exist.
    missing = set(TABLES[table].model_fields) - _columns()[table]
    assert not missing, f"{table} is missing columns for {sorted(missing)}"


@pytest.mark.parametrize(
    ("table", "column", "values"),
    [
        ("learning_sessions", "status", {s.value for s in SessionStatus}),
        ("learning_sessions", "state", {s.value for s in InterventionState}),
        ("recall_episodes", "signal", {s.value for s in RecallSignalKind}),
        ("intervention_events", "decision", {d.value for d in ConsentDecision}),
        ("session_concepts", "outcome", {o.value for o in ConceptOutcome}),
        ("mastery_records", "last_outcome", {o.value for o in ConceptOutcome}),
        ("conversation_messages", "role", {r.value for r in MessageRole}),
    ],
)
def test_enum_values_allowed_by_check_constraints(table, column, values):
    assert values <= _check_values(table, column)


def test_consent_sources_allowed():
    # 'timer' is written for unanswered requests and is not a ConsentSource.
    assert {s.value for s in ConsentSource} | {"timer"} <= _check_values("intervention_events", "source")


def test_timeout_auto_explain_allowed_for_assistance_rows():
    # A later migration widens both constraints; the newest definition wins.
    from app.schemas.enums import TIMEOUT_AUTO_EXPLAIN

    sql = _sql()
    decision = re.findall(r"add constraint intervention_events_decision_check check \((.*?)\);", sql, re.S)
    assistance = re.findall(r"add constraint assistance_requires_consent check \((.*?)\);", sql, re.S)
    assert decision and f"'{TIMEOUT_AUTO_EXPLAIN}'" in decision[-1]
    assert assistance and f"'{TIMEOUT_AUTO_EXPLAIN}'" in assistance[-1]
    # Every consent decision is still allowed by the widened constraint.
    assert {f"'{d.value}'" for d in ConsentDecision} <= set(re.findall(r"'[^']*'", decision[-1]))
