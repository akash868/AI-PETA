from fastapi import (
    APIRouter,
    Depends,
    File,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_student, required_role
from app.models.user_model import User
from app.schemas.student_profile_schema import (
    StudentDashboardResponse,
    StudentProfileResponse,
    StudentProfileUpdate,
    StudentPasswordUpdate,
)
from app.schemas.student_profile_schema import *
from app.services.student_profile_service import (
    get_student_dashboard_service,
    get_student_profile_service,
    update_student_password_service,
    update_student_profile_service,
    upload_student_profile_image_service,
)

from app.services.parent_teacher_contact_service import (
    add_new_email_service,
    update_email_service,
    verify_add_email_otp_service,
    verify_update_email_otp_service,
    delete_reference_email_service,
    add_new_phone_service,
    verify_add_phone_otp_service,
    update_phone_service,
    verify_update_phone_otp_service,
    delete_reference_phone_service,
)


router = APIRouter(
    prefix="/student",
    tags=["Student"],
)


@router.get(
    "/profile",
    response_model=StudentProfileResponse,
    status_code=status.HTTP_200_OK,
)
def get_student_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> StudentProfileResponse:
    return get_student_profile_service(db, current_user)


@router.patch(
    "/profile",
    response_model=StudentProfileResponse,
    status_code=status.HTTP_200_OK,
)
def update_student_profile(
    payload: StudentProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> StudentProfileResponse:
    return update_student_profile_service(
        db,
        current_user,
        payload,
    )

@router.patch(
    "/profile/password",
    status_code=status.HTTP_200_OK,
)
def update_student_password(
    password_update: StudentPasswordUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> dict:
    return update_student_password_service(
        db,
        current_user,
        password_update,
    )


@router.post(
    "/profile/image",
    response_model=StudentProfileResponse,
    status_code=status.HTTP_200_OK,
)
def upload_student_profile_image(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> StudentProfileResponse:
    return upload_student_profile_image_service(
        db,
        current_user,
        file,
    )


@router.get(
    "/dashboard",
    response_model=StudentDashboardResponse,
    status_code=status.HTTP_200_OK,
)
def get_student_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> StudentDashboardResponse:
    return get_student_dashboard_service(
        db,
        current_user,
    )

#------------Email part---------------

@router.post(
    "/profile/email/add",
    response_model=OTPSentResponse,
    status_code=status.HTTP_200_OK,
    summary="Add New Email",
)
def add_new_email(
    payload: AddEmailRequest,
    db: Session = Depends(get_db),
    current_user=Depends(
        required_role(["student"])
    ),
):
    return add_new_email_service(
        db=db,
        current_user=current_user,
        payload=payload,
    )


@router.post(
    "/profile/email/verify",
    response_model=OTPVerifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify Add Email OTP",
)
def verify_email_otp(
    payload: VerifyEmailOTPRequest,
    db: Session = Depends(get_db),
    current_user=Depends(
        required_role(["student"])
    ),
):
    return verify_add_email_otp_service(
        db=db,
        current_user=current_user,
        payload=payload,
    )


@router.post(
    "/profile/email/update",
    response_model=OTPSentResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Primary Email",
)
def update_email(
    payload: UpdateEmailRequest,
    db: Session = Depends(get_db),
    current_user=Depends(
        required_role(["student"])
    ),
):
    return update_email_service(
        db=db,
        current_user=current_user,
        payload=payload,
    )


@router.post(
    "/profile/email/update/verify",
    response_model=OTPVerifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify Update Email OTP",
)
def verify_update_email(
    payload: VerifyEmailOTPRequest,
    db: Session = Depends(get_db),
    current_user=Depends(
        required_role(["student"])
    ),
):
    return verify_update_email_otp_service(
        db=db,
        current_user=current_user,
        payload=payload,
    )


@router.delete(
    "/profile/email/reference",
    status_code=status.HTTP_200_OK,
    summary="Delete Reference Email",
)
def delete_reference_email(
    db: Session = Depends(get_db),
    current_user=Depends(
        required_role(["student"])
    ),
):
    return delete_reference_email_service(
        db=db,
        current_user=current_user,
    )


@router.post(
    "/profile/phone/add",
    response_model=PhoneOTPSentResponse,
    status_code=status.HTTP_200_OK,
    summary="Add New Phone Number",
)
def add_phone(
    payload: AddPhoneRequest,
    db: Session = Depends(get_db),
    current_user=Depends(
        required_role(["student"])
    ),
):
    return add_new_phone_service(
        db,
        current_user,
        payload,
    )


@router.post(
    "/profile/phone/verify",
    response_model=PhoneOTPVerifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify Add Phone OTP",
)
def verify_phone(
    payload: VerifyPhoneOTPRequest,
    db: Session = Depends(get_db),
    current_user=Depends(
        required_role(["student"])
    ),
):
    return verify_add_phone_otp_service(
        db,
        current_user,
        payload,
    )


@router.post(
    "/profile/phone/update",
    response_model=PhoneOTPSentResponse,
    summary="Update Primary Phone Number",
)
def update_phone(
    payload: UpdatePhoneRequest,
    db: Session = Depends(get_db),
    current_user=Depends(
        required_role(["student"])
    ),
):
    return update_phone_service(
        db=db,
        current_user=current_user,
        payload=payload,
    )


@router.post(
    "/profile/phone/update/verify",
    response_model=PhoneOTPVerifyResponse,
    summary="Verify Update Phone OTP",
)
def verify_update_phone(
    payload: VerifyPhoneOTPRequest,
    db: Session = Depends(get_db),
    current_user=Depends(
        required_role(["student"])
    ),
):
    return verify_update_phone_otp_service(
        db=db,
        current_user=current_user,
        payload=payload,
    )


@router.delete(
    "/profile/phone/reference",
    status_code=status.HTTP_200_OK,
    summary="Delete Reference Phone Number",
)
def delete_reference_phone(
    db: Session = Depends(get_db),
    current_user=Depends(
        required_role(["student"])
    ),
):
    return delete_reference_phone_service(
        db=db,
        current_user=current_user,
    )
