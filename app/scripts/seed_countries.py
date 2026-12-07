import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.country_model import Country


def seed_countries() -> None:
    db: Session = SessionLocal()

    try:
        countries_file = Path("app/seeds/countries.json")

        with countries_file.open(
            "r",
            encoding="utf-8",
        ) as file:
            countries = json.load(file)

        inserted = 0
        skipped = 0

        for country in countries:
            existing = (
                db.query(Country)
                .filter(
                    Country.iso_code == country["iso_code"]
                )
                .first()
            )

            if existing:
                existing.currency_code = country["currency_code"]
                existing.tax_rate = country["tax_rate"]

                skipped += 1
                continue

            db.add(
                Country(
                    name=country["name"],
                    iso_code=country["iso_code"],
                    phone_code=country["phone_code"],
                    currency_code=country["currency_code"],
                    tax_rate=country["tax_rate"],
                    default_language="en",
                    is_active=True,
                )
            )

            inserted += 1

        db.commit()

        print(f"Inserted : {inserted}")
        print(f"Skipped  : {skipped}")
        print("Country seeding completed successfully.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_countries()