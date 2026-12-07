from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_student
from app.models.address_model import AddressType
from app.models.user_model import User

from app.schemas.address_schema import AddressCreate, AddressUpdate, AddressResponse
from app.services import address_service as service
from app.services.address_service import AddressError

router = APIRouter(
    prefix="/student/addresses",
    tags=["Student - Addresses"],
)


@router.get("", response_model=list[AddressResponse])
def list_addresses(
    address_type: AddressType | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    return service.list_addresses(db, current_user, address_type)


@router.get("/{address_id}", response_model=AddressResponse)
def get_address(
    address_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    try:
        return service.get_address(db, current_user, address_id)
    except AddressError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.post("", response_model=AddressResponse)
def create_address(
    data: AddressCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    try:
        return service.create_address(db, current_user, data)
    except AddressError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.put("/{address_id}", response_model=AddressResponse)
def update_address(
    address_id: str,
    data: AddressUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    try:
        return service.update_address(db, current_user, address_id, data)
    except AddressError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.delete("/{address_id}", status_code=204)
def delete_address(
    address_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    try:
        service.delete_address(db, current_user, address_id)
    except AddressError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)