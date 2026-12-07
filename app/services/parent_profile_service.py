from fastapi import HTTPException, UploadFile, status

from sqlalchemy.orm import Session

from app.models.address_model import Address, AddressType
from app.models.country_model import Country
from app.models.parent_profile_model import ParentProfile

from app.models.parent_child_model import ParentChild

from app.models.user_model import User
from app.utils.user_utils import get_state_names, set_user_country

from app.models.student_profile_model import StudentProfile

from app.models.role_model import Role
from app.schemas.parent_profile_schema import ParentPasswordUpdate
from app.core.security import verify_password
from app.services.password_history_service import change_user_password
from app.services.content_url_service import resolve_secure_content_url
from app.utils.parent_image_upload import (
    delete_file_if_exists_parent,
    save_parent_profile_image,
)
 
def get_parent_profile(

    current_user,

    db: Session

):
 
    parent_profile = (

        db.query(ParentProfile)

        .filter(

            ParentProfile.user_id == current_user.id

        )

        .first()

    )
 
    if not parent_profile:

        raise HTTPException(

            status_code=404,

            detail="Parent profile not found."

        )
 
    return {

        "parent_profile_id": parent_profile.id,
        "full_name": current_user.full_name,
        "email": current_user.email,
        "phone_number": current_user.phone_number,
        "reference_email": current_user.reference_email,
        "reference_phone_number": current_user.reference_phone_number,
        "relationship_type": parent_profile.relationship_type,
        "profile_image_url": resolve_secure_content_url(current_user.profile_image_url),
        "parent_id": current_user.registration_number,
        "address": current_user.addresses.address_line_1 if current_user.addresses else None,
        "pincode": current_user.addresses.postal_code if current_user.addresses else None,
        "city": current_user.addresses.city if current_user.addresses else None,
        "state": current_user.addresses.state if current_user.addresses else None,
        "country_id": current_user.country_id,
        "country_name": current_user.country.name if current_user.country else None,

        "children": [

            {

                "id": child.id,

                "student_reference_id": child.student.id,
                
                "registration_number": child.student.registration_number,

                "child_name": child.student.full_name,

                "grade": child.student.student_profile.grade if child.student.student_profile else None,

                "school_name": child.student.student_profile.school_name if child.student.student_profile else None

            }

            for child in parent_profile.children

        ]

    }
 
def upload_parent_profile_image_service(
    db: Session,
    current_user: User,
    file: UploadFile,
):
    parent_profile = (
        db.query(ParentProfile)
        .filter(ParentProfile.user_id == current_user.id)
        .first()
    )

    if not parent_profile:
        raise HTTPException(
            status_code=404,
            detail="Parent profile not found.",
        )

    old_image_url = current_user.profile_image_url
    new_image_url = save_parent_profile_image(file, current_user.id)

    try:
        current_user.profile_image_url = new_image_url
        db.add(current_user)
        db.commit()
        db.refresh(current_user)
    except Exception:
        db.rollback()
        delete_file_if_exists_parent(new_image_url)
        raise

    if old_image_url != new_image_url:
        delete_file_if_exists_parent(old_image_url)

    return get_parent_profile(current_user, db)


def update_parent_profile(
    data,
    current_user,
    db: Session,
):
    parent_profile = (
        db.query(ParentProfile)
        .filter(
            ParentProfile.user_id == current_user.id
        )
        .first()
    )

    if not parent_profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent profile not found.",
        )

    try:
        # --------------------------------
        # Update Parent Profile
        # --------------------------------
        if data.relationship_type is not None:
            parent_profile.relationship_type = data.relationship_type

        # --------------------------------
        # Update User
        # --------------------------------
        if data.full_name is not None:
            current_user.full_name = data.full_name

        # --------------------------------
        # Update User Country FIRST
        # --------------------------------
        if data.country_id:
            set_user_country(
                db,
                current_user,
                data.country_id,
            )

        # --------------------------------
        # Find existing address
        # --------------------------------
        address = None

        if (
            "address" in data.model_fields_set
            or "pincode" in data.model_fields_set
            or "city" in data.model_fields_set
            or "state" in data.model_fields_set
            or "country_id" in data.model_fields_set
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
        # Determine effective country
        # --------------------------------
        country_id = (
            data.country_id
            or (address.country_id if address else None)
            or current_user.country_id
        )

        # --------------------------------
        # Create address if not exists
        # --------------------------------
        if (
            "address" in data.model_fields_set
            or "pincode" in data.model_fields_set
            or "city" in data.model_fields_set
            or "state" in data.model_fields_set
        ):
            if not address:
                if not data.address:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Address is required when creating a new address.",
                    )

                if not data.pincode:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Pincode is required when creating a new address.",
                    )

                if not data.city:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="City is required when creating a new address.",
                    )

                if not data.state:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="State is required when creating a new address.",
                    )

                if not country_id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Country is required when creating a new address.",
                    )

                # Validate state against selected country
                country = db.get(
                    Country,
                    country_id,
                )

                if (
                    country is None
                    or data.state not in get_state_names(
                        country.iso_code
                    )
                ):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Invalid state for the selected country.",
                    )

                address = Address(
                    user_id=current_user.id,
                    address_type=AddressType.SHIPPING,
                    address_line_1=data.address,
                    city=data.city,
                    state=data.state,
                    postal_code=data.pincode,
                    country_id=country_id,
                    is_default=True,
                )

                db.add(address)

            # --------------------------------
            # Update existing address
            # --------------------------------
            else:
                if "address" in data.model_fields_set:
                    address.address_line_1 = data.address

                if "pincode" in data.model_fields_set:
                    address.postal_code = data.pincode

                if "city" in data.model_fields_set:
                    address.city = data.city

                # Validate state against the effective country
                if "state" in data.model_fields_set:
                    country = db.get(
                        Country,
                        country_id,
                    )

                    if (
                        country is None
                        or data.state not in get_state_names(
                            country.iso_code
                        )
                    ):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Invalid state for the selected country.",
                        )

                    address.state = data.state

                # Update address country
                if data.country_id:
                    address.country_id = data.country_id

                db.add(address)

        # --------------------------------
        # Save changes
        # --------------------------------
        db.add(current_user)
        db.add(parent_profile)

        db.commit()

        db.refresh(parent_profile)
        db.refresh(current_user)

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Parent profile updated successfully.",
    }

def add_child(
    data,
    current_user,
    db: Session
):
 
    parent_profile = (
        db.query(ParentProfile)
        .filter(
            ParentProfile.user_id == current_user.id
        )
        .first()
    )
 
    if not parent_profile:
        raise HTTPException(
            status_code=404,
            detail="Parent profile not found."
        )
 
    student_user = (
        db.query(User)
        .filter(
            User.registration_number == data.student_registration_number
        )
        .first()
    )
 
    if not student_user:
        raise HTTPException(
            status_code=404,
            detail="Student not found."
        )
 
    student_role = (
        db.query(Role)
        .filter(
            Role.id == student_user.role_id
        )
        .first()
    )
 
    if (
        not student_role
        or student_role.name.lower() != "student"
    ):
        raise HTTPException(
            status_code=400,
            detail="User is not a student."
        )
 
    student_profile = (
        db.query(StudentProfile)
        .filter(
            StudentProfile.user_id ==
            student_user.id
        )
        .first()
    )
 
    if not student_profile:
        raise HTTPException(
            status_code=400,
            detail="Student profile not found."
        )
    
    # Check if the student is already linked to another parent
    already_linked_parent = (
        db.query(ParentChild)
        .filter(
            ParentChild.student_id == student_user.id
        )
        .first()
    )

    if already_linked_parent:
        raise HTTPException(
            status_code=400,
            detail="Student is already linked to another parent."
        )
 
    existing_child = (
        db.query(ParentChild)
        .filter(
            ParentChild.parent_profile_id
            == parent_profile.id,
            ParentChild.student_id
            == student_user.id
        )
        .first()
    )
 
    if existing_child:
        raise HTTPException(
            status_code=400,
            detail="This child is already linked to your account."
        )
 
    child = ParentChild(
        parent_profile_id=parent_profile.id,
        student_id=student_user.id
    )
 
    db.add(child)
 
    db.commit()
 
    return {
        "message":
        "Child added successfully."
    }



def remove_child(
    child_id: str,
    current_user,
    db: Session
):
 
    parent_profile = (
        db.query(ParentProfile)
        .filter(
            ParentProfile.user_id ==
            current_user.id
        )
        .first()
    )
 
    if not parent_profile:
        raise HTTPException(
            status_code=404,
            detail="Parent profile not found."
        )
 
    child = (
        db.query(ParentChild)
        .filter(
            ParentChild.student_id == child_id,
            ParentChild.parent_profile_id
            == parent_profile.id
        )
        .first()
    )
 
    if not child:
        raise HTTPException(
            status_code=404,
            detail="Child not found."
        )
 
    db.delete(child)
 
    db.commit()
 
    return {
        "message":
        "Child removed successfully."
    }
    
    
def update_parent_password_service(
    db: Session,
    current_user: User,
    password_update: ParentPasswordUpdate,
) -> dict:

    user = (
        db.query(User)
        .filter(
            User.id == current_user.id
        )
        .first()
    )

    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found."
        )

    if not verify_password(
        password_update.current_password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=400,
            detail="Current password is incorrect."
        )

    if (
        password_update.new_password
        != password_update.confirm_password
    ):
        raise HTTPException(
            status_code=400,
            detail="New password and confirm password do not match."
        )

    change_user_password(db, user, password_update.new_password)

    db.commit()

    return {
        "message": "Password updated successfully."
    }
    
    
def get_parent_dashboard_service(
    db: Session,
    current_user
):

    parent_profile = (
        db.query(ParentProfile)
        .filter(
            ParentProfile.user_id == current_user.id
        )
        .first()
    )

    if not parent_profile:
        raise HTTPException(
            status_code=404,
            detail="Parent profile not found."
        )

    parent_child = (
        db.query(ParentChild)
        .filter(
            ParentChild.parent_profile_id
            == parent_profile.id
        )
        .first()
    )

    if not parent_child:
        raise HTTPException(
            status_code=404,
            detail="Child not found."
        )

    student = (
        db.query(User)
        .filter(
            User.id == parent_child.student_id
        )
        .first()
    )

    student_profile = (
        db.query(StudentProfile)
        .filter(
            StudentProfile.user_id
            == student.id
        )
        .first()
    )

    return {
        "parent_id": parent_profile.id,
        "parent_name": current_user.full_name,
        "parent_email": current_user.email,
        "parent_phone_number": current_user.phone_number,
        "profile_image_url": resolve_secure_content_url(current_user.profile_image_url),
        "child": {
            "id": student.id,
            "name": student.full_name,
            "registration_number":
                student.registration_number,
            "grade":
                student_profile.grade,
            "school_name":
                student_profile.school_name
        },
        "progress": {
            "course_completion_percentage": 0
        },
        "tests": {
            "pending": 0,
            "ongoing": 0,
            "completed": 0
        }
    }    
    
    
def get_student_details_service(
    registration_number: str,
    db: Session
):

    student = (
        db.query(User)
        .filter(
            User.registration_number
            == registration_number
        )
        .first()
    )

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Student not found."
        )

    role = (
        db.query(Role)
        .filter(
            Role.id == student.role_id
        )
        .first()
    )

    if (
        not role
        or role.name.lower() != "student"
    ):
        raise HTTPException(
            status_code=400,
            detail="User is not a student."
        )

    student_profile = (
        db.query(StudentProfile)
        .filter(
            StudentProfile.user_id
            == student.id
        )
        .first()
    )
    
    if(not student_profile):
        raise HTTPException(
            status_code=400,
            detail="Student profile not found."
        )

    return {
        "id": student.id,
        "student_reference_id": student.id,
        "registration_number":
            student.registration_number,
        "child_name":
            student.full_name,
        "grade":
            student_profile.grade
            if student_profile
            else None,
        "school_name":
            student_profile.school_name
            if student_profile
            else None
    }
