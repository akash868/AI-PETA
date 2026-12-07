import json
from pathlib import Path

from country_state_city import Country


NAME_MAPPING = {
    "Antigua And Barbuda": "Antigua and Barbuda",
    "Bahamas The": "Bahamas",
    "Congo The Democratic Republic Of The": "Democratic Republic of the Congo",
    "Congo": "Republic of the Congo",
    "Cote D'Ivoire (Ivory Coast)": "Ivory Coast",
    "Croatia (Hrvatska)": "Croatia",
    "East Timor": "Timor-Leste",
    "Fiji Islands": "Fiji",
    "Gambia The": "Gambia",
    "Guernsey and Alderney": "Guernsey",
    "Korea North": "North Korea",
    "Korea South": "South Korea",
    "Macedonia": "North Macedonia",
    "Netherlands The": "Netherlands",
    "Papua new Guinea": "Papua New Guinea",
    "Saint Kitts And Nevis": "Saint Kitts and Nevis",
    "Saint Vincent And The Grenadines": "Saint Vincent and the Grenadines",
    "Swaziland": "Eswatini",
    "The Bahamas": "Bahamas",
    "The Gambia": "Gambia",
    "Trinidad And Tobago": "Trinidad and Tobago",
    "Turks And Caicos Islands": "Turks and Caicos Islands",
    "Virgin Islands (British)": "British Virgin Islands",
    "Virgin Islands (US)": "U.S. Virgin Islands",
}


def normalize_phone_code(
    phone_code: str | None,
) -> str | None:
    """
    Examples

    91 -> +91
    1-876 -> +1
    44-1481 -> +44
    1-809 and 1-829 -> +1
    """

    if not phone_code:
        return None

    phone_code = phone_code.strip()

    if " and " in phone_code:
        phone_code = phone_code.split(" and ")[0]

    if "-" in phone_code:
        phone_code = phone_code.split("-")[0]

    if not phone_code.startswith("+"):
        phone_code = f"+{phone_code}"

    return phone_code


def generate_countries() -> None:
    countries = Country.get_countries()

    output = []

    for country in sorted(
        countries,
        key=lambda item: item.name,
    ):
        data = country.to_dict()

        output.append(
            {
                "name": NAME_MAPPING.get(
                    data["name"],
                    data["name"],
                ),
                "iso_code": data["isoCode"],
                "phone_code": normalize_phone_code(
                    data["phoneCode"],
                ),
            }
        )

    output_path = Path(
        "app/seeds/countries.json",
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with output_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            output,
            file,
            indent=4,
            ensure_ascii=False,
        )

    print(
        f"Generated {len(output)} countries successfully."
    )


if __name__ == "__main__":
    generate_countries()