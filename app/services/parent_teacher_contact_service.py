from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.user_model import User
from app.models.otp_verification_model import OTPVerification
from app.core.enums import OTPType, OTPChannel
from app.utils.otp_utils import generate_otp
from app.utils.email_utils import send_email_otp
from app.utils.sms_utils import send_sms_otp
from app.schemas.parent_profile_schema import (
    AddEmailRequest,
    UpdateEmailRequest,
    VerifyEmailOTPRequest,
    OTPSentResponse,
    OTPVerifyResponse,
    AddPhoneRequest,
    UpdatePhoneRequest,
    VerifyPhoneOTPRequest,
    PhoneOTPSentResponse,
    PhoneOTPVerifyResponse,
)

OTP_EXPIRY_SECONDS = 60


def _invalidate_email_otps(
    db: Session,
    user_id: str,
) -> None:
    db.query(OTPVerification).filter(
        OTPVerification.user_id == user_id,
        OTPVerification.channel == OTPChannel.EMAIL,
        OTPVerification.is_used == False,
    ).update({"is_used": True})
    db.commit()


def _invalidate_phone_otps(
    db: Session,
    user_id: str,
) -> None:
    db.query(OTPVerification).filter(
        OTPVerification.user_id == user_id,
        OTPVerification.channel == OTPChannel.SMS,
        OTPVerification.is_used == False,
    ).update({"is_used": True})
    db.commit()


def _create_otp_record(
    db: Session,
    user_id: str,
    otp_code: str,
    channel: OTPChannel,
) -> OTPVerification:
    record = OTPVerification(
        user_id=user_id,
        otp_code=otp_code,
        otp_type=OTPType.REGISTRATION,
        channel=channel,
        expires_at=(
            datetime.utcnow()
            + timedelta(seconds=OTP_EXPIRY_SECONDS)
        ),
        is_used=False,
        attempts=0,
    )
    db.add(record)
    return record


def _get_valid_otp(
    db: Session,
    user_id: str,
    otp_code: str,
    channel: OTPChannel,
) -> OTPVerification:
    now = datetime.utcnow()

    expired = (
        db.query(OTPVerification)
        .filter(
            OTPVerification.user_id == user_id,
            OTPVerification.otp_code == otp_code,
            OTPVerification.channel == channel,
            OTPVerification.is_used == False,
            OTPVerification.expires_at <= now,
        )
        .order_by(OTPVerification.created_at.desc())
        .first()
    )
    if expired:
        expired.is_used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "OTP has expired. "
                "Please request a new one."
            ),
        )

    record = (
        db.query(OTPVerification)
        .filter(
            OTPVerification.user_id == user_id,
            OTPVerification.otp_code == otp_code,
            OTPVerification.channel == channel,
            OTPVerification.is_used == False,
            OTPVerification.expires_at > now,
        )
        .order_by(OTPVerification.created_at.desc())
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP.",
        )

    if record.attempts >= 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Too many attempts. "
                "Please request a new OTP."
            ),
        )

    record.attempts += 1
    db.add(record)
    db.commit()

    return record

# ═══════════════════════════════════════════════════
# EMAIL SERVICES
# ═══════════════════════════════════════════════════

def add_new_email_service(
    db: Session,
    current_user: User,
    payload: AddEmailRequest,
) -> OTPSentResponse:

    new_email = payload.new_email.strip().lower()

    if (
        current_user.email
        and current_user.email.lower() == new_email
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email is already your primary email.",
        )

    if (
        current_user.reference_email
        and current_user.reference_email.lower() == new_email
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email is already your reference email.",
        )

    existing = (
        db.query(User)
        .filter(User.email == new_email)
        .first()
    )

    if existing and existing.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already exists.",
        )

    existing_reference = (
        db.query(User)
        .filter(User.reference_email == new_email)
        .first()
    )

    if existing_reference and existing_reference.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already exists.",
        )

    _invalidate_email_otps(
        db,
        current_user.id,
    )

    otp_code = generate_otp()

    _create_otp_record(
        db,
        current_user.id,
        otp_code,
        OTPChannel.EMAIL,
    )

    sent = send_email_otp(
        new_email,
        otp_code,
    )

    if not sent:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to send OTP.",
        )

    db.commit()

    return OTPSentResponse(
        message="OTP sent successfully.",
        email=new_email,
    )


def verify_add_email_otp_service(
    db: Session,
    current_user: User,
    payload: VerifyEmailOTPRequest,
) -> OTPVerifyResponse:

    new_email = payload.email.strip().lower()

    # Cannot use current primary email
    if (
        current_user.email
        and current_user.email.lower() == new_email
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email is already your primary email.",
        )

    # Cannot use current reference email
    if (
        current_user.reference_email
        and current_user.reference_email.lower() == new_email
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This is already your email address.",
        )

    # Check duplicate primary email
    existing = (
        db.query(User)
        .filter(User.email == new_email)
        .first()
    )

    if existing and existing.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email already exists.",
        )

    # Check duplicate reference email
    existing_ref = (
        db.query(User)
        .filter(User.reference_email == new_email)
        .first()
    )

    if existing_ref and existing_ref.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email already exists.",
        )

    record = _get_valid_otp(
        db=db,
        user_id=current_user.id,
        otp_code=payload.otp_code,
        channel=OTPChannel.EMAIL,
    )

    record.is_used = True

    # First email added becomes the primary; later ones are the reference.
    if current_user.email:
        current_user.reference_email = new_email
    else:
        current_user.email = new_email

    db.add(record)
    db.add(current_user)

    db.commit()
    db.refresh(current_user)

    return OTPVerifyResponse(
        message="New email added successfully.",
        success=True,
    )


def update_email_service(
    db: Session,
    current_user: User,
    payload: UpdateEmailRequest,
) -> OTPSentResponse:
    new_email = payload.update_email.strip().lower()

    # Cannot use current primary email
    if (
        current_user.email
        and current_user.email.lower() == new_email
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New email cannot be the same as current email.",
        )

    # Check duplicate primary email
    existing = (
        db.query(User)
        .filter(User.email == new_email)
        .first()
    )

    if existing and existing.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email already exists.",
        )

    # Check duplicate reference email
    existing_ref = (
        db.query(User)
        .filter(User.reference_email == new_email)
        .first()
    )

    if existing_ref and existing_ref.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email already exists.",
        )

    # Remove previous email OTPs
    _invalidate_email_otps(
        db,
        current_user.id,
    )

    otp_code = generate_otp()

    _create_otp_record(
        db=db,
        user_id=current_user.id,
        otp_code=otp_code,
        channel=OTPChannel.EMAIL,
    )

    sent = send_email_otp(
        new_email,
        otp_code,
    )

    if not sent:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send OTP.",
        )

    db.commit()

    return OTPSentResponse(
        message="OTP sent successfully.",
        email=new_email,
    )


def verify_update_email_otp_service(
    db: Session,
    current_user: User,
    payload: VerifyEmailOTPRequest,
) -> OTPVerifyResponse:

    new_email = payload.email.strip().lower()

    # Cannot be the current primary email
    if (
        current_user.email
        and current_user.email.lower() == new_email
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New email cannot be the same as your current email.",
        )

    # Check duplicate primary email
    existing = (
        db.query(User)
        .filter(User.email == new_email)
        .first()
    )

    if existing and existing.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email already exists.",
        )

    # Check duplicate reference email
    existing_ref = (
        db.query(User)
        .filter(User.reference_email == new_email)
        .first()
    )

    if existing_ref and existing_ref.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email already exists.",
        )

    record = _get_valid_otp(
        db=db,
        user_id=current_user.id,
        otp_code=payload.otp_code,
        channel=OTPChannel.EMAIL,
    )

    record.is_used = True

    # If updating with the current reference email, swap them
    if (
        current_user.reference_email
        and current_user.reference_email.lower() == new_email
    ):
        old_primary = current_user.email
        current_user.email = current_user.reference_email
        current_user.reference_email = old_primary

    else:
        # New email -> update only primary
        current_user.email = new_email
        # Keep reference_email unchanged

    db.add(record)
    db.add(current_user)

    db.commit()
    db.refresh(current_user)

    return OTPVerifyResponse(
        message="Email updated successfully.",
        success=True,
    )

# ═══════════════════════════════════════════════════
# PHONE SERVICES
# ═══════════════════════════════════════════════════

def delete_reference_email_service(
    db: Session,
    current_user: User,
) -> dict:
    if not current_user.reference_email:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Reference email not found.",
        )

    current_user.reference_email = None
    db.add(current_user)
    db.commit()
    db.refresh(current_user)

    return {
        "message": "Reference email deleted successfully.",
    }


def add_new_phone_service(
    db: Session,
    current_user: User,
    payload: AddPhoneRequest,
) -> PhoneOTPSentResponse:

    new_phone = payload.new_phone_number.strip()

    if not new_phone.startswith("+"):
        new_phone = f"+{new_phone}"

    # Cannot use current primary phone
    if (
        current_user.phone_number
        and current_user.phone_number == new_phone
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This phone number already exists.",
        )

    # Cannot use current reference phone
    if (
        current_user.reference_phone_number
        and current_user.reference_phone_number == new_phone
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This phone number is already your reference phone number.",
        )

    # Check duplicate primary phone
    existing = (
        db.query(User)
        .filter(User.phone_number == new_phone)
        .first()
    )

    if existing and existing.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This phone number already exists.",
        )

    # Check duplicate reference phone
    existing_ref = (
        db.query(User)
        .filter(User.reference_phone_number == new_phone)
        .first()
    )

    if existing_ref and existing_ref.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This phone number already exists.",
        )

    _invalidate_phone_otps(
        db,
        current_user.id,
    )

    otp_code = send_sms_otp(phone_number=new_phone)

    if not otp_code:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send OTP.",
        )

    _create_otp_record(
        db=db,
        user_id=current_user.id,
        otp_code=otp_code,
        channel=OTPChannel.SMS,
    )

    db.commit()

    return PhoneOTPSentResponse(
        message="OTP sent successfully.",
        phone_number=new_phone,
    )


def verify_add_phone_otp_service(
    db: Session,
    current_user: User,
    payload: VerifyPhoneOTPRequest,
) -> PhoneOTPVerifyResponse:

    phone = payload.phone_number.strip()

    if not phone.startswith("+"):
        phone = f"+{phone}"

    # Cannot use current primary phone
    if (
        current_user.phone_number
        and current_user.phone_number == phone
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This phone number already exists.",
        )

    # Cannot use current reference phone
    if (
        current_user.reference_phone_number
        and current_user.reference_phone_number == phone
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This phone number already exists.",
        )

    # Check duplicate primary phone
    existing = (
        db.query(User)
        .filter(User.phone_number == phone)
        .first()
    )

    if existing and existing.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This phone number already exists.",
        )

    # Check duplicate reference phone
    existing_ref = (
        db.query(User)
        .filter(User.reference_phone_number == phone)
        .first()
    )

    if existing_ref and existing_ref.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This phone number already exists.",
        )

    # Verify OTP
    record = _get_valid_otp(
        db=db,
        user_id=current_user.id,
        otp_code=payload.otp_code,
        channel=OTPChannel.SMS,
    )

    record.is_used = True

    # First number added becomes the primary; later ones are the reference.
    if current_user.phone_number:
        current_user.reference_phone_number = phone
    else:
        current_user.phone_number = phone

    db.add(record)
    db.add(current_user)

    db.commit()
    db.refresh(current_user)

    return PhoneOTPVerifyResponse(
        message="New phone number added successfully.",
        success=True,
    )


def update_phone_service(
    db: Session,
    current_user: User,
    payload: UpdatePhoneRequest,
) -> PhoneOTPSentResponse:

    new_phone = payload.update_phone_number.strip()

    if not new_phone.startswith("+"):
        new_phone = f"+{new_phone}"

    # Cannot be the current primary phone
    if (
        current_user.phone_number
        and current_user.phone_number == new_phone
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New phone number and current phone number cannot be the same.",
        )


    # Check duplicate primary phone
    existing = (
        db.query(User)
        .filter(User.phone_number == new_phone)
        .first()
    )

    if existing and existing.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This phone number already exists.",
        )

    # Invalidate previous SMS OTPs
    _invalidate_phone_otps(
        db,
        current_user.id,
    )

    # Generate and send OTP
    otp_code = send_sms_otp(phone_number=new_phone)

    if not otp_code:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send OTP.",
        )

    _create_otp_record(
        db=db,
        user_id=current_user.id,
        otp_code=otp_code,
        channel=OTPChannel.SMS,
    )

    db.commit()

    return PhoneOTPSentResponse(
        message="OTP sent successfully.",
        phone_number=new_phone,
    )


def verify_update_phone_otp_service(
    db: Session,
    current_user: User,
    payload: VerifyPhoneOTPRequest,
) -> PhoneOTPVerifyResponse:

    new_phone = payload.phone_number.strip()

    if not new_phone.startswith("+"):
        new_phone = f"+{new_phone}"

    # Cannot be the current primary phone
    if (
        current_user.phone_number
        and current_user.phone_number == new_phone
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New phone number and current phone number cannot be the same.",
        )

    # Check duplicate primary phone
    existing = (
        db.query(User)
        .filter(User.phone_number == new_phone)
        .first()
    )

    if existing and existing.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This phone number already exists.",
        )

    # Check duplicate reference phone
    existing_ref = (
        db.query(User)
        .filter(User.reference_phone_number == new_phone)
        .first()
    )

    if existing_ref and existing_ref.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This phone number already exists.",
        )

    # Verify OTP
    record = _get_valid_otp(
        db=db,
        user_id=current_user.id,
        otp_code=payload.otp_code,
        channel=OTPChannel.SMS,
    )

    record.is_used = True

    # If updating with the current reference phone, swap them
    if (
        current_user.reference_phone_number
        and current_user.reference_phone_number == new_phone
    ):
        old_primary = current_user.phone_number
        current_user.phone_number = current_user.reference_phone_number
        current_user.reference_phone_number = old_primary

    else:
        # New phone -> update only primary
        current_user.phone_number = new_phone
        # Keep the existing reference phone unchanged

    db.add(record)
    db.add(current_user)

    db.commit()
    db.refresh(current_user)

    return PhoneOTPVerifyResponse(
        message="Phone number updated successfully.",
        success=True,
    )


def delete_reference_phone_service(
    db: Session,
    current_user: User,
) -> dict:
    if not current_user.reference_phone_number:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Reference phone number not found.",
        )

    current_user.reference_phone_number = None
    db.add(current_user)
    db.commit()
    db.refresh(current_user)

    return {
        "message": "Reference phone number deleted successfully.",
    }
