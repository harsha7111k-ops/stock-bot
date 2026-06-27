"""Command line interface for the personal credit ledger."""

from __future__ import annotations

import argparse
from decimal import Decimal

from ledger import add_loan, connect, export_csv, list_loans, record_payment, totals


def money(value: Decimal) -> str:
    return f"{value:.2f}"


def print_loans(loans) -> None:
    if not loans:
        print("No loans found.")
        return

    header = f"{'ID':<4} {'Borrower':<22} {'Principal':>12} {'Paid':>12} {'Balance':>12} {'Issued':<12} {'Due':<12} Status"
    print(header)
    print("-" * len(header))
    for loan in loans:
        print(
            f"{loan.id:<4} {loan.borrower:<22} {money(loan.principal):>12} "
            f"{money(loan.amount_paid):>12} {money(loan.balance):>12} "
            f"{loan.issued_on:<12} {(loan.due_on or '-'): <12} {loan.status}"
        )
        if loan.note:
            print(f"     Note: {loan.note}")

    principal, paid, balance = totals(loans)
    print("-" * len(header))
    print(f"{'TOTAL':<27} {money(principal):>12} {money(paid):>12} {money(balance):>12}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Track loans you have given and payments received.")
    parser.add_argument("--db", default="credit_ledger.db", help="SQLite database path (default: credit_ledger.db)")
    subparsers = parser.add_subparsers(dest="command", required=True)

    add_parser = subparsers.add_parser("add", help="Add a loan you gave to someone")
    add_parser.add_argument("borrower", help="Borrower's name")
    add_parser.add_argument("amount", help="Loan amount, for example 1500 or 1500.50")
    add_parser.add_argument("--issued-on", help="Date loan was given (YYYY-MM-DD); defaults to today")
    add_parser.add_argument("--due-on", help="Optional due date (YYYY-MM-DD)")
    add_parser.add_argument("--note", default="", help="Optional note")

    pay_parser = subparsers.add_parser("pay", help="Record a payment received for a loan")
    pay_parser.add_argument("loan_id", type=int, help="Loan ID")
    pay_parser.add_argument("amount", help="Payment amount")
    pay_parser.add_argument("--paid-on", help="Payment date (YYYY-MM-DD); defaults to today")
    pay_parser.add_argument("--note", default="", help="Optional payment note")

    list_parser = subparsers.add_parser("list", help="List loans")
    list_parser.add_argument("--all", action="store_true", help="Include fully paid/closed loans")

    export_parser = subparsers.add_parser("export", help="Export all loans to CSV")
    export_parser.add_argument("output", help="Output CSV path")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    with connect(args.db) as connection:
        if args.command == "add":
            loan_id = add_loan(connection, args.borrower, args.amount, args.issued_on, args.due_on, args.note)
            print(f"Added loan #{loan_id} for {args.borrower}.")
        elif args.command == "pay":
            record_payment(connection, args.loan_id, args.amount, args.paid_on, args.note)
            print(f"Recorded payment for loan #{args.loan_id}.")
        elif args.command == "list":
            print_loans(list_loans(connection, include_closed=args.all))
        elif args.command == "export":
            path = export_csv(connection, args.output)
            print(f"Exported ledger to {path}.")
        else:
            parser.error("Unknown command")


if __name__ == "__main__":
    main()
