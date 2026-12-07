import json
from pathlib import Path


def verify_countries() -> None:
    countries_file = Path("app/seeds/countries.json")

    with countries_file.open(
        "r",
        encoding="utf-8",
    ) as file:
        countries = json.load(file)

    print("=" * 60)
    print("COUNTRY DATASET VERIFICATION")
    print("=" * 60)

    total_countries = len(countries)
    print(f"Total Countries : {total_countries}")

    seen_iso_codes = set()
    seen_names = set()

    duplicate_iso_codes = []
    duplicate_names = []
    missing_phone_codes = []

    for country in countries:
        name = country["name"]
        iso_code = country["iso_code"]
        phone_code = country["phone_code"]

        if iso_code in seen_iso_codes:
            duplicate_iso_codes.append(iso_code)
        else:
            seen_iso_codes.add(iso_code)

        if name in seen_names:
            duplicate_names.append(name)
        else:
            seen_names.add(name)

        if not phone_code:
            missing_phone_codes.append(name)

    print(f"Unique ISO Codes : {len(seen_iso_codes)}")
    print(f"Unique Names     : {len(seen_names)}")

    print("\nDuplicate ISO Codes :", len(duplicate_iso_codes))
    if duplicate_iso_codes:
        for iso_code in duplicate_iso_codes:
            print(f" - {iso_code}")

    print("\nDuplicate Names :", len(duplicate_names))
    if duplicate_names:
        for name in duplicate_names:
            print(f" - {name}")

    print("\nMissing Phone Codes :", len(missing_phone_codes))
    if missing_phone_codes:
        for name in missing_phone_codes:
            print(f" - {name}")

    if (
        not duplicate_iso_codes
        and not duplicate_names
        and not missing_phone_codes
    ):
        print("\n✅ Verification Passed")
    else:
        print("\n❌ Verification Failed")


if __name__ == "__main__":
    verify_countries()