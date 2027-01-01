import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

os.environ.setdefault("SECRET_KEY", "test-only-secret-key-at-least-32-chars")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as campus_app


@pytest.mark.parametrize("status", ["SUBMITTED", "UNDER_REVIEW", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "REJECTED"])
def test_admin_report_status_filter(monkeypatch, status):
    connection = MagicMock()
    cursor = connection.cursor.return_value
    cursor.fetchall.return_value = []
    monkeypatch.setattr(campus_app, "get_db_connection", lambda: connection)

    campus_app.fetch_reports("ADMIN", 1, status=status)

    query, params = cursor.execute.call_args.args
    assert "r.status = %s" in query
    assert params == (status,)
