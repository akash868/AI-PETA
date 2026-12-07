from sqlalchemy.orm import Session

from app.models.address_model import Address, AddressType
from app.models.country_model import Country
from app.models.user_model import User

from app.schemas.address_schema import AddressCreate, AddressUpdate, AddressResponse


class AddressError(Exception):
    
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def _get_country_or_error(db: Session, country_id: str) -> Country:
    country = db.query(Country).filter(Country.id == country_id).first()
    if country is None:
        raise AddressError("Invalid country selected.", status_code=400)
    return country


def _to_response(address: Address) -> AddressResponse:
    return AddressResponse(
        id=address.id,
        address_type=address.address_type,
        address_line_1=address.address_line_1,
        address_line_2=address.address_line_2,
        city=address.city,
        state=address.state,
        postal_code=address.postal_code,
        country_id=address.country_id,
        country_name=address.country.name,
        country_iso_code=address.country.iso_code,
        is_default=address.is_default,
    )


def _unset_existing_default(db: Session, user_id: str, address_type: AddressType) -> None:
    
    db.query(Address).filter(
        Address.user_id == user_id,
        Address.address_type == address_type,
        Address.is_default == True,  # noqa: E712
    ).update({"is_default": False})


def list_addresses(
    db: Session, current_user: User, address_type: AddressType | None = None
) -> list[AddressResponse]:
    query = db.query(Address).filter(Address.user_id == current_user.id)
    if address_type is not None:
        query = query.filter(Address.address_type == address_type)
    addresses = query.all()
    return [_to_response(a) for a in addresses]


def get_address(db: Session, current_user: User, address_id: str) -> AddressResponse:
    address = _get_address_or_error(db, current_user.id, address_id)
    return _to_response(address)


def _get_address_or_error(db: Session, user_id: str, address_id: str) -> Address:
    address = (
        db.query(Address)
        .filter(Address.id == address_id, Address.user_id == user_id)
        .first()
    )
    if address is None:
        raise AddressError("Address not found.", status_code=404)
    return address


def create_address(
    db: Session, current_user: User, data: AddressCreate
) -> AddressResponse:
    country = _get_country_or_error(db, data.country_id)

    if data.is_default:
        _unset_existing_default(db, current_user.id, data.address_type)

    address = Address(
        user_id=current_user.id,
        address_type=data.address_type,
        address_line_1=data.address_line_1,
        address_line_2=data.address_line_2,
        city=data.city,
        state=data.state,
        postal_code=data.postal_code,
        country_id=country.id,
        is_default=data.is_default,
    )
    db.add(address)
    db.commit()
    db.refresh(address)

    return _to_response(address)


def update_address(
    db: Session, current_user: User, address_id: str, data: AddressUpdate
) -> AddressResponse:
    address = _get_address_or_error(db, current_user.id, address_id)

    update_data = data.model_dump(exclude_unset=True)

    if "country_id" in update_data:
        country = _get_country_or_error(db, update_data["country_id"])
        address.country_id = country.id

    if update_data.get("is_default"):
        target_type = update_data.get("address_type", address.address_type)
        _unset_existing_default(db, current_user.id, target_type)

    for field in ("address_type", "address_line_1", "address_line_2", "city", "state", "postal_code", "is_default"):
        if field in update_data:
            setattr(address, field, update_data[field])

    db.commit()
    db.refresh(address)

    return _to_response(address)


def delete_address(db: Session, current_user: User, address_id: str) -> None:
    address = _get_address_or_error(db, current_user.id, address_id)
    db.delete(address)
    db.commit()


def get_default_billing_address(db: Session, user_id: str) -> Address | None:
   
    return (
        db.query(Address)
        .filter(
            Address.user_id == user_id,
            Address.address_type == AddressType.BILLING,
            Address.is_default == True,  # noqa: E712
        )
        .first()
    )