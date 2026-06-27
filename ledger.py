"""Persistent credit ledger for tracking loans you have given."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Iterable

MONEY_QUANT = Decimal("0.01")


@dataclass(frozen=True)
class Loan:
    id: int
    borrower: str
    principal: Decimal
    amount_paid: Decimal
    balance: Decimal
    issued_on: str
    due_on: str | None
    note: str
    status: str


def connect(db_path: str | Path = "credit_ledger.db") -> sqlite3.Connection:
    """Open the ledger database and ensure the schema exists."""
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    initialize(connection)
    return connection


def initialize(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS loans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            borrower TEXT NOT NULL,
            principal_cents INTEGER NOT NULL CHECK (principal_cents > 0),
            issued_on TEXT NOT NULL,
            due_on TEXT,
            note TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            loan_id INTEGER NOT NULL REFERENCES loans(id) ON DELETE CASCADE,
            amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
            paid_on TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    connection.commit()


def parse_money(value: str | int | float | Decimal) -> int:
    """Convert a money value to integer cents."""
    try:
        amount = Decimal(str(value)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid amount: {value}") from exc

    if amount <= 0:
        raise ValueError("Amount must be greater than zero")
    return int(amount * 100)


def cents_to_money(cents: int) -> Decimal:
    return (Decimal(cents) / 100).quantize(MONEY_QUANT)


def validate_date(value: str | None, field_name: str) -> str | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise ValueError(f"{field_name} must use YYYY-MM-DD format") from exc


def add_loan(
    connection: sqlite3.Connection,
    borrower: str,
    amount: str | int | float | Decimal,
    issued_on: str | None = None,
    due_on: str | None = None,
    note: str = "",
) -> int:
    borrower = borrower.strip()
    if not borrower:
        raise ValueError("Borrower is required")

    issued_date = validate_date(issued_on or date.today().isoformat(), "issued_on")
    due_date = validate_date(due_on, "due_on")
    cursor = connection.execute(
        """
        INSERT INTO loans (borrower, principal_cents, issued_on, due_on, note)
        VALUES (?, ?, ?, ?, ?)
        """,
        (borrower, parse_money(amount), issued_date, due_date, note.strip()),
    )
    connection.commit()
    return int(cursor.lastrowid)


def record_payment(
    connection: sqlite3.Connection,
    loan_id: int,
    amount: str | int | float | Decimal,
    paid_on: str | None = None,
    note: str = "",
) -> None:
    if get_loan(connection, loan_id) is None:
        raise ValueError(f"Loan #{loan_id} does not exist")

    paid_date = validate_date(paid_on or date.today().isoformat(), "paid_on")
    connection.execute(
        """
        INSERT INTO payments (loan_id, amount_cents, paid_on, note)
        VALUES (?, ?, ?, ?)
        """,
        (loan_id, parse_money(amount), paid_date, note.strip()),
    )
    refresh_status(connection, loan_id)
    connection.commit()


def refresh_status(connection: sqlite3.Connection, loan_id: int) -> None:
    row = connection.execute(
        """
        SELECT loans.principal_cents - COALESCE(SUM(payments.amount_cents), 0) AS balance_cents
        FROM loans
        LEFT JOIN payments ON payments.loan_id = loans.id
        WHERE loans.id = ?
        GROUP BY loans.id
        """,
        (loan_id,),
    ).fetchone()
    if row is None:
        return
    status = "closed" if row["balance_cents"] <= 0 else "open"
    connection.execute("UPDATE loans SET status = ? WHERE id = ?", (status, loan_id))


def get_loan(connection: sqlite3.Connection, loan_id: int) -> Loan | None:
    rows = list_loans(connection, include_closed=True, loan_id=loan_id)
    return rows[0] if rows else None


def list_loans(
    connection: sqlite3.Connection,
    include_closed: bool = False,
    loan_id: int | None = None,
) -> list[Loan]:
    filters = []
    params: list[object] = []
    if not include_closed:
        filters.append("loans.status = 'open'")
    if loan_id is not None:
        filters.append("loans.id = ?")
        params.append(loan_id)
    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""

    rows = connection.execute(
        f"""
        SELECT
            loans.id,
            loans.borrower,
            loans.principal_cents,
            COALESCE(SUM(payments.amount_cents), 0) AS paid_cents,
            loans.issued_on,
            loans.due_on,
            loans.note,
            loans.status
        FROM loans
        LEFT JOIN payments ON payments.loan_id = loans.id
        {where_clause}
        GROUP BY loans.id
        ORDER BY loans.issued_on DESC, loans.id DESC
        """,
        params,
    ).fetchall()

    return [row_to_loan(row) for row in rows]


def row_to_loan(row: sqlite3.Row) -> Loan:
    principal = cents_to_money(row["principal_cents"])
    amount_paid = cents_to_money(row["paid_cents"])
    balance = cents_to_money(row["principal_cents"] - row["paid_cents"])
    return Loan(
        id=row["id"],
        borrower=row["borrower"],
        principal=principal,
        amount_paid=amount_paid,
        balance=balance,
        issued_on=row["issued_on"],
        due_on=row["due_on"],
        note=row["note"],
        status=row["status"],
    )


def totals(loans: Iterable[Loan]) -> tuple[Decimal, Decimal, Decimal]:
    loans = list(loans)
    return (
        sum((loan.principal for loan in loans), Decimal("0.00")),
        sum((loan.amount_paid for loan in loans), Decimal("0.00")),
        sum((loan.balance for loan in loans), Decimal("0.00")),
    )


def export_csv(connection: sqlite3.Connection, output_path: str | Path) -> Path:
    import csv

    path = Path(output_path)
    loans = list_loans(connection, include_closed=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "borrower", "principal", "paid", "balance", "issued_on", "due_on", "status", "note"])
        for loan in loans:
            writer.writerow([
                loan.id,
                loan.borrower,
                loan.principal,
                loan.amount_paid,
                loan.balance,
                loan.issued_on,
                loan.due_on or "",
                loan.status,
                loan.note,
            ])
    return path
