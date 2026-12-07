from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.models.address_model import Address, AddressType
from app.models.country_model import Country
from app.utils.user_utils import get_state_names, set_user_country
from app.models.user_model import User
from app.repository.teacher_profile_repository import (
    get_subjects_by_ids,
    get_teacher_dashboard_stats,
    get_teacher_profile_by_user_id,
    replace_teacher_subjects,
)
from app.schemas.teacher_profile_schema import (
    TeacherDashboardResponse,
    TeacherPasswordUpdate,
    TeacherProfileResponse,
    TeacherProfileUpdate,
)
from app.utils.teacher_image_upload import (
    delete_file_if_exists_teacher,
    save_teacher_profile_image,
)
from app.services.content_url_service import resolve_secure_content_url

# Change these imports based on your actual password utility file.
from app.core.security import verify_password
from app.services.password_history_service import change_user_password


def build_teacher_profile_response(
    user: User,
    profile,
) -> TeacherProfileResponse:

    subjects = [
        item.subject.name
        for item in profile.subjects
    ]

    # --------------------------------
    # Get user's default address
    # --------------------------------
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

    return TeacherProfileResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone_number=user.phone_number,
        reference_email=user.reference_email,
        reference_phone_number=user.reference_phone_number,
        subjects=subjects,
        years_of_experience=profile.years_of_experience,
        qualification=profile.qualification,
        bio=profile.bio,
        profile_image=resolve_secure_content_url(
            user.profile_image_url
        ),
        pincode=address.postal_code if address else None,
        address=address.address_line_1 if address else None,
        city=address.city if address else None,
        state=address.state if address else None,
        teacher_id=user.registration_number,
        country_id=user.country_id,
        country_name=user.country.name if user.country else None,
    )


def get_teacher_profile_service(
    db: Session,
    current_user: User,
) -> TeacherProfileResponse:
    profile = get_teacher_profile_by_user_id(
        db,
        current_user.id,
    )

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    return build_teacher_profile_response(
        current_user,
        profile,
    )


def update_teacher_profile_service(
    db: Session,
    current_user: User,
    teacher_update: TeacherProfileUpdate,
) -> TeacherProfileResponse:

    profile = get_teacher_profile_by_user_id(
        db,
        current_user.id,
    )

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    try:
        # --------------------------------
        # Update User fields
        # --------------------------------
        if teacher_update.full_name is not None:
            current_user.full_name = teacher_update.full_name

        # --------------------------------
        # Update Teacher Profile fields
        # --------------------------------
        if teacher_update.qualification is not None:
            profile.qualification = teacher_update.qualification

        if teacher_update.years_of_experience is not None:
            profile.years_of_experience = (
                teacher_update.years_of_experience.value
            )

        if teacher_update.bio is not None:
            profile.bio = teacher_update.bio

        # --------------------------------
        # Update User Country first
        # --------------------------------
        if teacher_update.country_id:
            set_user_country(
                db,
                current_user,
                teacher_update.country_id,
            )

        # --------------------------------
        # Find existing address
        # --------------------------------
        address = None

        if (
            "address" in teacher_update.model_fields_set
            or "pincode" in teacher_update.model_fields_set
            or "city" in teacher_update.model_fields_set
            or "state" in teacher_update.model_fields_set
            or "country_id" in teacher_update.model_fields_set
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

            # Fallback to SHIPPING address
            if not address:
                address = (
                    db.query(Address)
                    .filter(
                        Address.user_id == current_user.id,
                        Address.address_type == AddressType.SHIPPING,
                    )
                    .first()
                )

            # Fallback to BILLING address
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
        # Determine country for address
        # --------------------------------
        country_id = (
            teacher_update.country_id
            or (address.country_id if address else None)
            or current_user.country_id
        )

        # --------------------------------
        # Create / Update Address
        # --------------------------------
        if (
            "address" in teacher_update.model_fields_set
            or "pincode" in teacher_update.model_fields_set
            or "city" in teacher_update.model_fields_set
            or "state" in teacher_update.model_fields_set
        ):

            # --------------------------------
            # Create new address
            # --------------------------------
            if not address:

                if not teacher_update.address:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Address is required when creating a new address.",
                    )

                if not teacher_update.pincode:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Pincode is required when creating a new address.",
                    )

                if not teacher_update.city:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="City is required when creating a new address.",
                    )

                if not teacher_update.state:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="State is required when creating a new address.",
                    )

                if not country_id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Country is required when creating a new address.",
                    )

                # Validate state against the selected country
                country = db.get(
                    Country,
                    country_id,
                )

                if (
                    country is None
                    or teacher_update.state
                    not in get_state_names(country.iso_code)
                ):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Invalid state for the selected country.",
                    )

                address = Address(
                    user_id=current_user.id,
                    address_type=AddressType.SHIPPING,
                    address_line_1=teacher_update.address,
                    postal_code=teacher_update.pincode,
                    city=teacher_update.city,
                    state=teacher_update.state,
                    country_id=country_id,
                    is_default=True,
                )

                db.add(address)

            # --------------------------------
            # Update existing address
            # --------------------------------
            else:

                if "address" in teacher_update.model_fields_set:
                    if teacher_update.address is None:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Address cannot be empty.",
                        )

                    address.address_line_1 = teacher_update.address

                if "pincode" in teacher_update.model_fields_set:
                    if teacher_update.pincode is None:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Pincode cannot be empty.",
                        )

                    address.postal_code = teacher_update.pincode

                if "city" in teacher_update.model_fields_set:
                    if teacher_update.city is None:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="City cannot be empty.",
                        )

                    address.city = teacher_update.city

                if "state" in teacher_update.model_fields_set:
                    if teacher_update.state is None:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="State cannot be empty.",
                        )

                    if not country_id:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Country is required to update state.",
                        )

                    # Validate state against the effective country
                    country = db.get(
                        Country,
                        country_id,
                    )

                    if (
                        country is None
                        or teacher_update.state
                        not in get_state_names(country.iso_code)
                    ):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Invalid state for the selected country.",
                        )

                    address.state = teacher_update.state

                # Update address country
                if teacher_update.country_id:
                    address.country_id = teacher_update.country_id

                db.add(address)

        # --------------------------------
        # Update Teacher Subjects
        # --------------------------------
        if teacher_update.subject_ids is not None:
            subjects = get_subjects_by_ids(
                db,
                teacher_update.subject_ids,
            )

            if len(subjects) != len(teacher_update.subject_ids):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="One or more subjects are invalid.",
                )

            replace_teacher_subjects(
                db,
                profile.id,
                teacher_update.subject_ids,
            )

        # --------------------------------
        # Save Changes
        # --------------------------------
        db.add(current_user)
        db.add(profile)

        db.commit()

        db.refresh(current_user)
        db.refresh(profile)

    except Exception:
        db.rollback()
        raise

    return build_teacher_profile_response(
        current_user,
        profile,
    )


def update_teacher_password_service(
    db: Session,
    current_user: User,
    password_update: TeacherPasswordUpdate,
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


def upload_teacher_profile_image_service(
    db: Session,
    current_user: User,
    file: UploadFile,
) -> TeacherProfileResponse:
    profile = get_teacher_profile_by_user_id(
        db,
        current_user.id,
    )

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    old_image_url = current_user.profile_image_url

    new_image_url = save_teacher_profile_image(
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
        delete_file_if_exists_teacher(new_image_url)
        raise

    if old_image_url != new_image_url:
        delete_file_if_exists_teacher(old_image_url)

    return build_teacher_profile_response(
        current_user,
        profile,
    )


def get_teacher_dashboard_service(
    db: Session,
    current_user: User,
) -> TeacherDashboardResponse:
    profile = get_teacher_profile_by_user_id(
        db,
        current_user.id,
    )

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    subjects = [
        item.subject.name
        for item in profile.subjects
    ]

    dashboard_stats = get_teacher_dashboard_stats(
    db,
    profile.id,
    )

    return TeacherDashboardResponse(
    full_name=current_user.full_name,
    email=current_user.email,
    phone_number=current_user.phone_number,
        profile_image=resolve_secure_content_url(current_user.profile_image_url),
    role=current_user.role.name
    if current_user.role
    else None,
    subjects=subjects,
    years_of_experience=profile.years_of_experience,
    qualification=profile.qualification,
    subjects_handling=len(profile.subjects),
    assessments_assigned=dashboard_stats.courses_created or 0,
    students_above_80=dashboard_stats.students_above_80 or 0,
)
