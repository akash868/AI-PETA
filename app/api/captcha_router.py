from fastapi import APIRouter

from app.services.captcha_service import issue_captcha

router = APIRouter(prefix="/captcha", tags=["Captcha"])


@router.get("/new")
def new_captcha():
    """Issue a fresh CAPTCHA challenge. Returns the id (sent back with login for
    server-side validation) and the text the frontend renders as the image."""
    return issue_captcha()
