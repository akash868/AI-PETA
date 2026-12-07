from typing import Any

from app.core.security import verify_password
from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.models.address_model import Address, AddressType
from app.models.country_model import Country
from app.utils.user_utils import get_state_names, set_user_country
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.repository.student_profile_repository import (
    get_student_profile_by_user_id,
)
from app.schemas.student_profile_schema import (
    StudentDashboardResponse,
    StudentPasswordUpdate,
    StudentProfileResponse,
    StudentProfileUpdate,
)
from app.utils.student_image_upload import (
    delete_file_if_exists,
    save_student_profile_image,
)
from app.services.content_url_service import resolve_secure_content_url
from app.services.password_history_service import change_user_password

from app.repository.student_learning_interest_repository import (
    get_student_learning_interest_ids,
    replace_student_learning_interests,
)





def enum_value(value: Any) -> Any:
    """Return an enum's database value or the original value"""
    return getattr(value, "value", value)


def build_student_profile_response(
    db: Session,
    user: User,
    profile: StudentProfile | None,
) -> StudentProfileResponse:

    # Get default address
    address = next(
        (
            item
            for item in user.addresses
            if item.is_default
        ),
        None,
    )

    # Fallback to shipping address
    if not address:
        address = next(
            (
                item
                for item in user.addresses
                if item.address_type == AddressType.SHIPPING
            ),
            None,
        )

    # Fallback to billing address
    if not address:
        address = next(
            (
                item
                for item in user.addresses
                if item.address_type == AddressType.BILLING
            ),
            None,
        )

    # profile is None until the student completes profile setup;
    # account-level fields are still returned.
    return StudentProfileResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        grade=profile.grade if profile else None,
        phone_number=user.phone_number,
        reference_email=user.reference_email,
        reference_phone_number=user.reference_phone_number,
        school_name=profile.school_name if profile else None,
        learning_interests=(
            get_student_learning_interest_ids(
                db,
                profile.id,
            )
            if profile
            else []
        ),
        preferred_learning_style=(
            profile.preferred_learning_style
            if profile
            else None
        ),
        profile_image=resolve_secure_content_url(
            user.profile_image_url
        ),
        student_id=user.registration_number,
        address=address.address_line_1 if address else None,
        pincode=address.postal_code if address else None,
        city=address.city if address else None,
        state=address.state if address else None,
        country_id=(
            address.country_id
            if address
            else user.country_id
        ),
        country_name=(
            address.country.name
            if address and address.country
            else (
                user.country.name
                if user.country
                else None
            )
        ),
    )


def get_student_profile_service(
    db: Session,
    current_user: User,
) -> StudentProfileResponse:
    profile = get_student_profile_by_user_id(
        db,
        current_user.id,
    )

    return build_student_profile_response(
        db,
        current_user,
        profile,
    )


def update_student_profile_service(
    db: Session,
    current_user: User,
    payload: StudentProfileUpdate,
) -> StudentProfileResponse:

    profile = get_student_profile_by_user_id(
        db,
        current_user.id,
    )

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found.",
        )

    update_data = payload.model_dump(exclude_unset=True)

    try:
        # --------------------------------
        # Update User fields
        # --------------------------------
        if "full_name" in update_data:
            current_user.full_name = update_data["full_name"]

        if "phone_number" in update_data:
            phone = update_data["phone_number"]

            if phone and not phone.startswith("+"):
                phone = f"+{phone}"

            current_user.phone_number = phone

        # --------------------------------
        # Update Student Profile fields
        # --------------------------------
        if "grade" in update_data:
            profile.grade = enum_value(
                update_data["grade"]
            )

        if "school_name" in update_data:
            profile.school_name = update_data["school_name"]

        if "learning_interests" in update_data:
            replace_student_learning_interests(
                db=db,
                student_profile_id=profile.id,
                subject_ids=update_data["learning_interests"],
            )

        if "preferred_learning_style" in update_data:
            profile.preferred_learning_style = enum_value(
                update_data["preferred_learning_style"]
            )

        # --------------------------------
        # Find existing address
        # --------------------------------
        address = None

        if (
            "address" in update_data
            or "pincode" in update_data
            or "city" in update_data
            or "state" in update_data
            or "country_id" in update_data
        ):
            # Default address
            address = (
                db.query(Address)
                .filter(
                    Address.user_id == current_user.id,
                    Address.is_default.is_(True),
                )
                .first()
            )

            # Fallback to shipping address
            if not address:
                address = (
                    db.query(Address)
                    .filter(
                        Address.user_id == current_user.id,
                        Address.address_type == AddressType.SHIPPING,
                    )
                    .first()
                )

            # Fallback to billing address
            if not address:
                address = (
                    db.query(Address)
                    .filter(
                        Address.user_id == current_user.id,
                        Address.address_type == AddressType.BILLING,
                    )
                    .first()
                )

        # --------------------------------
        # Effective country
        # --------------------------------
        effective_country_id = (
            update_data.get("country_id")
            or (address.country_id if address else None)
            or current_user.country_id
        )

        # --------------------------------
        # Update / Create Address
        # --------------------------------
        if (
            "address" in update_data
            or "pincode" in update_data
            or "city" in update_data
            or "state" in update_data
        ):

            # --------------------------------
            # Create new address
            # --------------------------------
            if not address:

                if not update_data.get("address"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Address is required when creating a new address.",
                    )

                if not update_data.get("pincode"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Pincode is required when creating a new address.",
                    )

                if not update_data.get("city"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="City is required when creating a new address.",
                    )

                if not update_data.get("state"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="State is required when creating a new address.",
                    )

                if not effective_country_id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Country is required when creating a new address.",
                    )

                # Validate state against selected country
                country = db.get(
                    Country,
                    effective_country_id,
                )

                if (
                    country is None
                    or update_data["state"]
                    not in get_state_names(country.iso_code)
                ):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Invalid state for the selected country.",
                    )

                address = Address(
                    user_id=current_user.id,
                    address_type=AddressType.SHIPPING,
                    address_line_1=update_data["address"],
                    city=update_data["city"],
                    state=update_data["state"],
                    postal_code=update_data["pincode"],
                    country_id=effective_country_id,
                    is_default=True,
                )

                db.add(address)

            # --------------------------------
            # Update existing address
            # --------------------------------
            else:

                if "address" in update_data:
                    address.address_line_1 = update_data["address"]

                if "pincode" in update_data:
                    address.postal_code = update_data["pincode"]

                if "city" in update_data:
                    address.city = update_data["city"]

                # Validate state against the effective country
                if "state" in update_data:
                    if not effective_country_id:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Country is required to update state.",
                        )

                    country = db.get(
                        Country,
                        effective_country_id,
                    )

                    if (
                        country is None
                        or update_data["state"]
                        not in get_state_names(country.iso_code)
                    ):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Invalid state for the selected country.",
                        )

                    address.state = update_data["state"]

                # Update address country
                if "country_id" in update_data:
                    address.country_id = update_data["country_id"]

                db.add(address)

        # --------------------------------
        # Update User country
        # --------------------------------
        if update_data.get("country_id"):
            set_user_country(
                db,
                current_user,
                update_data["country_id"],
            )

        # --------------------------------
        # Save changes
        # --------------------------------
        db.add(current_user)
        db.add(profile)

        db.commit()

        db.refresh(current_user)
        db.refresh(profile)

    except Exception:
        db.rollback()
        raise

    return build_student_profile_response(
        db,
        current_user,
        profile,
    )

def update_student_password_service(
    db: Session,
    current_user: User,
    password_update: StudentPasswordUpdate,
) -> dict:
    if password_update.new_password != password_update.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password and confirm password do not match.",
        )

    if not verify_password(
        password_update.current_password,
        current_user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    try:
        change_user_password(db, current_user, password_update.new_password)

        db.commit()
        db.refresh(current_user)

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Password updated successfully.",
    }

def upload_student_profile_image_service(
    db: Session,
    current_user: User,
    file: UploadFile,
) -> StudentProfileResponse:
    profile = get_student_profile_by_user_id(
        db,
        current_user.id,
    )

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found.",
        )

    old_image_url = current_user.profile_image_url

    new_image_url = save_student_profile_image(
        file,
        current_user.id,
    )

    try:
        current_user.profile_image_url = new_image_url

        db.add(current_user)
        db.commit()
        db.refresh(current_user)

    except Exception:
        db.rollback()
        delete_file_if_exists(new_image_url)
        raise

    if old_image_url != new_image_url:
        delete_file_if_exists(old_image_url)

    return build_student_profile_response(
        db,
        current_user,
        profile,
    )


def get_student_dashboard_service(
    db: Session,
    current_user: User,
) -> StudentDashboardResponse:
    profile = get_student_profile_by_user_id(
        db,
        current_user.id,
    )

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found.",
        )

    return StudentDashboardResponse(
        full_name=current_user.full_name,
        grade=profile.grade,
        learning_interests=get_student_learning_interest_ids(
            db,
            profile.id,
        ),
        pending_tasks=0,
        ongoing_courses=0,
        completed_courses=0,
    )
