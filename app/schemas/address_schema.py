from pydantic import BaseModel, Field

from app.models.address_model import AddressType


class AddressCreate(BaseModel):
    address_type: AddressType
    address_line_1: str = Field(..., max_length=255)
    address_line_2: str | None = Field(None, max_length=255)
    city: str = Field(..., max_length=100)
    state: str = Field(..., max_length=100)
    postal_code: str = Field(..., max_length=20)
    country_id: str
    is_default: bool = False


class AddressUpdate(BaseModel):
    address_type: AddressType | None = None
    address_line_1: str | None = Field(None, max_length=255)
    address_line_2: str | None = Field(None, max_length=255)
    city: str | None = Field(None, max_length=100)
    state: str | None = Field(None, max_length=100)
    postal_code: str | None = Field(None, max_length=20)
    country_id: str | None = None
    is_default: bool | None = None


class AddressResponse(BaseModel):
    id: str
    address_type: AddressType
    address_line_1: str
    address_line_2: str | None
    city: str
    state: str
    postal_code: str
    country_id: str
    country_name: str
    country_iso_code: str
    is_default: bool

    class Config:
        from_attributes = True