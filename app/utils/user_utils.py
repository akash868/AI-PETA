# app/utils/user_utils.py

from functools import lru_cache

from country_state_city import State
from sqlalchemy.orm import Session
from sqlalchemy import or_
from fastapi import HTTPException, status
from app.models.address_model import AddressType
from app.models.country_model import Country
from app.models.user_model import User


def get_user_by_identifier(db: Session, identifier: str):
    return (
        db.query(User)
        .filter(
            or_(
                User.email == identifier,
                User.phone_number == identifier
            )
        )
        .first()
    )

def set_user_country(db: Session, user: User, country_id: str) -> None:
    """Validate and apply a profile country change (student, teacher, parent)."""
    if db.get(Country, country_id) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid country.")

    # users has a unique (country_id, phone_number) constraint; check it here so
    # a clash is a clear 409 instead of an IntegrityError 500 on commit.
    if user.phone_number and country_id != user.country_id:
        clash = (
            db.query(User.id)
            .filter(
                User.country_id == country_id,
                User.phone_number == user.phone_number,
                User.id != user.id,
            )
            .first()
        )
        if clash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This phone number is already registered in the selected country.",
            )

    user.country_id = country_id


@lru_cache(maxsize=None)
def get_state_names(iso_code: str) -> tuple[str, ...]:
    """State/province names for a country, from the bundled country-state-city data."""
    return tuple(sorted(s.name for s in State.get_states_of_country(iso_code)))

