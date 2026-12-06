"""Read-only, privacy-scoped SQLite monitoring queries."""

import math
import os
from datetime import datetime, timezone


_RECORD_COLUMNS = {
    "users": (
        ("id", "created_at"),
        "id = ?",
    ),
    "verified_bills": (
        (
            "id", "provider_format", "billing_start", "billing_end", "billing_days",
            "previous_reading", "current_reading", "reported_units", "payable_amount",
            "tariff_label", "verified", "created_at",
        ),
        "user_id = ?",
    ),
    "meter_readings": (
        ("id", "timestamp", "cumulative_reading", "created_at"),
        "user_id = ?",
    ),
    "user_settings": (
        ("key", "value"),
        "user_id = ?",
    ),
    "app_settings": (
        ("key", "'[redacted]' AS value"),
        "1 = 1",
    ),
}
_SEARCH_COLUMNS = {
    "users": ("CAST(id AS TEXT)", "created_at"),
    "verified_bills": (
        "CAST(id AS TEXT)", "provider_format", "billing_start", "billing_end",
        "CAST(reported_units AS TEXT)", "CAST(payable_amount AS TEXT)", "tariff_label",
    ),
    "meter_readings": ("timestamp", "CAST(cumulative_reading AS TEXT)"),
    "user_settings": ("key", "value"),
    "app_settings": ("key",),
}


def build_monitor_report(
    connection,
    database_path,
    user_id,
    alert_count,
    selected_table=None,
    search="",
    page=1,
    page_size=25,
    last_successful_check=None,
):
    """Check health and return aggregate metadata plus only safe user-owned rows."""
    connection.execute("SELECT 1").fetchone()
    checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    tables = [
        row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    catalog = []
    for table_name in tables:
        columns = connection.execute(
            f"PRAGMA table_info({_quote_identifier(table_name)})"
        ).fetchall()
        relationships = connection.execute(
            f"PRAGMA foreign_key_list({_quote_identifier(table_name)})"
        ).fetchall()
        count = connection.execute(
            f"SELECT COUNT(*) FROM {_quote_identifier(table_name)}"
        ).fetchone()[0]
        catalog.append({
            "name": table_name,
            "count": count,
            "columns": [
                {
                    "name": column[1],
                    "type": column[2] or "unspecified",
                    "primary_key": bool(column[5]),
                    "sensitive": column[1] in {"password_hash", "payload"},
                }
                for column in columns
            ],
            "relationships": [
                {"table": relation[2], "from": relation[3], "to": relation[4]}
                for relation in relationships
            ],
        })

    counts = {
        "verified_bills": connection.execute(
            "SELECT COUNT(*) FROM verified_bills WHERE verified = 1"
        ).fetchone()[0],
        "unverified_bills": connection.execute(
            "SELECT COUNT(*) FROM verified_bills WHERE verified = 0"
        ).fetchone()[0],
        "meter_readings": connection.execute(
            "SELECT COUNT(*) FROM meter_readings"
        ).fetchone()[0],
        "alerts": alert_count,
        "registered_users": connection.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0],
    }

    activity_values = []
    for table_name in ("users", "verified_bills", "meter_readings"):
        row = connection.execute(
            f"SELECT MAX(created_at) FROM {_quote_identifier(table_name)}"
        ).fetchone()
        if row and row[0]:
            activity_values.append(row[0])

    selected = None
    if selected_table:
        if selected_table not in tables:
            raise ValueError("Choose a table from the available list.")
        selected = _read_table(
            connection,
            selected_table,
            user_id,
            search.strip()[:100],
            page,
            page_size,
        )

    try:
        database_size = os.path.getsize(database_path)
    except OSError:
        database_size = None

    return {
        "engine": "SQLite",
        "database_name": os.path.basename(database_path),
        "database_location": os.path.abspath(database_path),
        "connection_status": "Connected",
        "last_successful_check": checked_at,
        "previous_successful_check": last_successful_check,
        "table_count": len(tables),
        "tables": catalog,
        "counts": counts,
        "latest_activity": max(activity_values) if activity_values else None,
        "database_size_bytes": database_size,
        "selected_table": selected,
    }


def _read_table(connection, table_name, user_id, search, page, page_size):
    if page < 1:
        raise ValueError("Page must be a positive number.")
    if page_size < 1 or page_size > 100:
        raise ValueError("Page size must be between 1 and 100.")
    if table_name not in _RECORD_COLUMNS:
        return {
            "name": table_name,
            "columns": [],
            "records": [],
            "record_count": 0,
            "page": page,
            "pages": 0,
            "search": search,
            "message": "Schema and aggregate count are available; record browsing is disabled for this table.",
        }

    columns, owner_clause = _RECORD_COLUMNS[table_name]
    where_parts = [owner_clause]
    parameters = [user_id] if table_name != "app_settings" else []
    if search:
        search_parts = [f"CAST({column} AS TEXT) LIKE ?" for column in _SEARCH_COLUMNS[table_name]]
        where_parts.append("(" + " OR ".join(search_parts) + ")")
        parameters.extend([f"%{search}%"] * len(search_parts))
    where_clause = " AND ".join(where_parts)
    select_columns = ", ".join(columns)
    quoted_table = _quote_identifier(table_name)
    count = connection.execute(
        f"SELECT COUNT(*) FROM {quoted_table} WHERE {where_clause}",
        parameters,
    ).fetchone()[0]
    pages = math.ceil(count / page_size) if count else 0
    page = min(page, max(pages, 1))
    order_column = "timestamp" if table_name == "meter_readings" else (
        "id" if table_name in {"users", "verified_bills"} else "key"
    )
    offset = (page - 1) * page_size
    records = connection.execute(
        f"SELECT {select_columns} FROM {quoted_table} WHERE {where_clause} "
        f"ORDER BY {_quote_identifier(order_column)} DESC LIMIT ? OFFSET ?",
        (*parameters, page_size, offset),
    ).fetchall()
    return {
        "name": table_name,
        "columns": [
            column.rsplit(" AS ", 1)[-1].strip('"')
            if " AS " in column else column.strip('"')
            for column in columns
        ],
        "records": [dict(row) for row in records],
        "record_count": count,
        "page": page,
        "pages": pages,
        "search": search,
        "message": None,
    }


def _quote_identifier(identifier):
    """Quote an identifier read from SQLite metadata or a fixed allowlist."""
    return '"' + identifier.replace('"', '""') + '"'
