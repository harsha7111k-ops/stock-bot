# Personal Credit Ledger

A small command-line app for saving and tracking loans you have given to other people. It stores data in a local SQLite database and can export the ledger to CSV.

## Features

- Add a loan with borrower, amount, issue date, optional due date, and note.
- Record repayments against a loan.
- Automatically mark loans as `closed` once payments cover the principal.
- List open loans or all loans with totals.
- Export the complete ledger to CSV.

## Usage

```bash
python main.py add "Rahul" 5000 --issued-on 2026-06-27 --due-on 2026-07-27 --note "Emergency cash"
python main.py pay 1 1000 --paid-on 2026-07-01 --note "First repayment"
python main.py list
python main.py list --all
python main.py export ledger.csv
```

By default the app writes to `credit_ledger.db` in the current directory. Use `--db` to choose another database file:

```bash
python main.py --db my_loans.db list --all
```

## Data safety

The database is a regular SQLite file. Back up `credit_ledger.db` regularly if it contains important records.
