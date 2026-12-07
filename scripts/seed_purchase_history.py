"""
Seed sample purchase history for the student Settings screen.

Creates courses (if absent) plus an order + payment + invoice per purchase, so
GET /api/v1/payments/history and /{id}/details return real rows.

Dev fixture only — never run against production. Idempotent: re-running
reuses rows it already created rather than duplicating them.

    python scripts/seed_purchase_history.py
    python scripts/seed_purchase_history.py --clear   # remove seeded rows
"""

import argparse
import json
import sys
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402

# Marks every row this script creates, so --clear can find them again.
SEED_TAG = "SEED"

CURRENCY = "USD"

# (course title, price, tax, days since purchase, payment status)
PURCHASES = [
    ("Cloud Infrastructure", Decimal("134.23"), Decimal("14.77"), 30, "SUCCESS"),
    ("Distributed Systems", Decimal("134.23"), Decimal("14.77"), 60, "SUCCESS"),
    ("Advanced Machine Learning", Decimal("234.23"), Decimal("15.77"), 90, "SUCCESS"),
    ("Data Engineering Foundations", Decimal("119.00"), Decimal("11.90"), 120, "SUCCESS"),
    ("Kubernetes in Production", Decimal("149.00"), Decimal("14.90"), 200, "SUCCESS"),
    # Not paid — exercises the failed/pending branches of the status pill.
    ("Applied Cryptography", Decimal("99.00"), Decimal("9.90"), 15, "FAILED"),
    # Purchased over a year ago, so it renders as Expired.
    ("Intro to Databases", Decimal("79.00"), Decimal("7.90"), 400, "SUCCESS"),
]


def _scalar(db, sql, **params):
    return db.execute(text(sql), params).scalar()


def main(do_clear: bool) -> int:
    db = SessionLocal()
    try:
        student_id = _scalar(db, "SELECT id FROM student_profiles LIMIT 1")
        if not student_id:
            print("No student_profiles row — create a student account first.")
            return 1

        if do_clear:
            # Delete in FK order: invoices -> payments -> orders.
            db.execute(
                text("DELETE FROM invoices WHERE invoice_number LIKE :t"), {"t": f"{SEED_TAG}-%"}
            )
            db.execute(
                text("DELETE FROM payments WHERE transaction_id LIKE :t"), {"t": f"{SEED_TAG}%"}
            )
            # Orders carry no tag, so clear the ones left parentless.
            db.execute(
                text(
                    "DELETE FROM orders WHERE id NOT IN"
                    " (SELECT order_id FROM payments)"
                    " AND id NOT IN (SELECT order_id FROM invoices)"
                    " AND status IN ('PAID','FAILED')"
                )
            )
            db.commit()
            print("Seeded purchase rows removed.")
            return 0

        # Reuse the existing course's category/creator/instructor so the new
        # courses satisfy their foreign keys without inventing more rows.
        template = db.execute(
            text(
                "SELECT category_id, created_by, instructor_teacher_profile_id"
                " FROM courses LIMIT 1"
            )
        ).fetchone()
        if not template:
            print("No courses row to copy category/instructor from.")
            return 1
        category_id, created_by, instructor_id = template

        student = db.execute(
            text(
                "SELECT u.full_name, u.email, u.phone_number"
                " FROM student_profiles sp JOIN users u ON u.id = sp.user_id"
                " WHERE sp.id = :sid"
            ),
            {"sid": student_id},
        ).fetchone()
        full_name, email, phone = student

        # Keys must match what payment_service.get_payment_details reads:
        # full_name / email / phone_number / address.
        billing_json = json.dumps(
            {
                "full_name": full_name or "Student",
                "email": email or "student@example.edu",
                "phone_number": phone or "+1 (555) 012-3456",
                "address": {
                    "address_line_1": "123 Campus Drive",
                    "city": "San Francisco",
                    "state": "CA",
                    "postal_code": "94102",
                    "country": "US",
                },
            }
        )

        now = datetime.now()
        created = 0

        for index, (title, price, tax, days_ago, pay_status) in enumerate(PURCHASES, start=1):
            amount = price + tax
            purchased_at = now - timedelta(days=days_ago)

            course_id = _scalar(db, "SELECT id FROM courses WHERE title = :t", t=title)
            if not course_id:
                course_id = str(uuid.uuid4())
                db.execute(
                    text(
                        "INSERT INTO courses (id, created_by, category_id,"
                        " instructor_teacher_profile_id, title, description,"
                        " difficulty_level, status, is_active, created_at, updated_at)"
                        " VALUES (:id, :by, :cat, :inst, :title, :desc,"
                        " 'INTERMEDIATE', 'PUBLISHED', 1, :ts, :ts)"
                    ),
                    {
                        "id": course_id,
                        "by": created_by,
                        "cat": category_id,
                        "inst": instructor_id,
                        "title": title,
                        "desc": f"{title} — seeded sample course.",
                        "ts": purchased_at,
                    },
                )

            transaction_id = f"{SEED_TAG}TXN{index:06d}"
            if _scalar(
                db,
                "SELECT id FROM payments WHERE transaction_id = :t",
                t=transaction_id,
            ):
                continue  # already seeded

            # id is varchar(36): a plain UUID only. Seeded orders are
            # identified via their payment's tagged transaction_id.
            order_id = str(uuid.uuid4())
            payment_id = str(uuid.uuid4())
            order_status = "PAID" if pay_status == "SUCCESS" else "FAILED"

            db.execute(
                text(
                    "INSERT INTO orders (id, student_id, course_id, price, tax_amount,"
                    " amount, currency, status, expires_at, created_at, updated_at)"
                    " VALUES (:id, :sid, :cid, :price, :tax, :amt, :cur, :st,"
                    " :exp, :ts, :ts)"
                ),
                {
                    "id": order_id,
                    "sid": student_id,
                    "cid": course_id,
                    "price": price,
                    "tax": tax,
                    "amt": amount,
                    "cur": CURRENCY,
                    "st": order_status,
                    "exp": purchased_at + timedelta(days=1),
                    "ts": purchased_at,
                },
            )

            db.execute(
                text(
                    "INSERT INTO payments (id, order_id, provider, transaction_id,"
                    " amount, currency, payment_method, status, paid_at,"
                    " created_at, updated_at)"
                    " VALUES (:id, :oid, 'STRIPE', :txn, :amt, :cur, 'CARD',"
                    " :st, :paid, :ts, :ts)"
                ),
                {
                    "id": payment_id,
                    "oid": order_id,
                    "txn": transaction_id,
                    "amt": amount,
                    "cur": CURRENCY,
                    "st": pay_status,
                    "paid": purchased_at if pay_status == "SUCCESS" else None,
                    "ts": purchased_at,
                },
            )

            # Only settled payments get an invoice.
            if pay_status == "SUCCESS":
                db.execute(
                    text(
                        "INSERT INTO invoices (id, invoice_number, order_id, payment_id,"
                        " student_id, course_id, amount, tax, currency, billing_details,"
                        " status, issued_at, created_at, updated_at)"
                        " VALUES (:id, :num, :oid, :pid, :sid, :cid, :amt, :tax, :cur,"
                        " :bill, 'GENERATED', :ts, :ts, :ts)"
                    ),
                    {
                        "id": str(uuid.uuid4()),
                        "num": f"{SEED_TAG}-{purchased_at.year}-{index:05d}",
                        "oid": order_id,
                        "pid": payment_id,
                        "sid": student_id,
                        "cid": course_id,
                        "amt": amount,
                        "tax": tax,
                        "cur": CURRENCY,
                        "bill": billing_json,
                        "ts": purchased_at,
                    },
                )

            created += 1

        db.commit()
        print(f"Seeded {created} purchase(s) for student {student_id}.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--clear", action="store_true", help="remove seeded rows")
    raise SystemExit(main(parser.parse_args().clear))
