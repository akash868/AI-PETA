from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import BASE_DIR
from app.core.database import Base, engine
from app.api import (
    auth_routes,
    auth_login,
    phone_registration,
    admin_rbca,
    admin_manage_user,
)

from app.services.live_class_services.live_class_service import (
    start_class_started_scheduler,
    stop_class_started_scheduler,
)

from contextlib import asynccontextmanager

from app.services.live_class_reminder_scheduler import (
    start_reminder_scheduler,
    stop_reminder_scheduler,
)


from app.models.user_model import User
from app.models.otp_verification_model import OTPVerification
from app.models.user_session_model import UserSession
from app.models.password_history_model import PasswordHistory
from app.models.student_profile_model import StudentProfile
from app.models.teacher_profile_model import TeacherProfile
from app.models.parent_profile_model import ParentProfile
from app.authotp.otp_router import router as otp_router
from app.api.phone_registration import router as phone_router
from app.api.auth_login import router as auth_login
from app.api.dropdown_router import router as dropdown_router
from app.scripts.seed_roles import seed_roles
from app.scripts.seed_countries import seed_countries
from app.scripts.seed_subjects import seed_subjects
from app.scripts.seed_permissions import seed_permissions
from app.scripts.create_admin import create_admin
from app.scripts.seed_course_categories import seed_course_categories
from app.api.parent_profile_router import router as parent_profile_router
from app.api.student_routes import router as student_router
from app.api.teacher_routes import router as teacher_router
from app.api.course_router import router as course_router
from app.api.course_curriculum import router as teacher_routers
from app.api.upload_lessons_content import router as lesson_router
from app.api.captcha_router import router as captcha_router
from app.api.ai_tutor_route import router as ai_tutor_router
from app.api.student_course_access_api import router as student_course_access_router
from app.api.course_builder_overview_api import router as course_builder_overview_router
from app.api.course_builder_intended_learners_api import (
    router as course_builder_intended_learners_router,
)
from app.api.course_builder_course_structure_api import (
    router as course_builder_course_structure_router,
)
from app.api.course_builder_captions_api import router as course_builder_captions_router
from app.api.teacher_lessons_filmEdit import router as film_edit_router

# from app.api.course_builder_course_structure_api import router as course_builder_course_structure_router
from app.api.course_builder_curriculum import router as course_builder_curriculum_router
from app.api.course_builder_landing_page_api import (
    router as course_builder_landing_page_router,
)
from app.api.course_builder_accessibility_api import (
    router as course_builder_accessibility_router,
)
from app.api.course_builder_pricing_api import router as course_builder_pricing_router
from app.api.course_builder_promotions_api import (
    router as course_builder_promotions_router,
)
from app.api.course_builder_messages_api import router as course_builder_messages_router
from app.api.adaptive_learning_api import router as adaptive_learning_router
from app.api.skill_gap_api import router as skill_gap_router
from app.api.learning_path_routes import router as learning_path_router
from app.api.student_learning_progress_api import (
    router as student_learning_progress_router,
)
from app.api.ai_recommendation_router import router as ai_recommendation_router
from app.api.student_progress import router as student_progress_router
from app.api.ai_course_recommendation_router import (
    router as ai_course_recommendation_router,
)
from app.api.student_video_routes import router as student_video_router
from app.models.student_video_upload_model import StudentVideoUpload
from app.api.file_management import router as file_management_router
from app.api.assessment_question_api import router as assessment_question_router

from app.api.address_api import router as address_router
from app.api.course_purchase_api import router as course_purchase_router

from app.api.payment_router import router as payment_router
from app.api.payment_webhook_router import router as payment_webhook_router
from app.api.invoice_router import router as invoice_router
from app.api.student_assessment_api import router as student_assessment_router

from app.api.assessment_api import router as assessment_router
from app.api.manual_evaluation_api import router as manual_evaluation_router
from app.api.browse_courses_api import router as browse_courses_router
from app.api.student_assessment_result_router import (
    router as student_assessment_result_router,
)
from app.api.student_overdue_assessment_router import (
    router as student_overdue_assessment_router,
)
from app.api.student_assignment_overdue_router import (
    router as student_assignment_overdue_router,
)
from app.api.student_assessment_completed import (
    router as student_assessment_completed_router,
)
from app.api.assessment_evaluation_router import (
    router as assessment_evaluation_router,
)

# from app.api.ai_recommended_steps_router import router as ai_recommended_steps_router
# As we are using alembic for migrations, we don't need to create tables here. Alembic will handle that.
# Base.metadata.create_all(bind=engine)

from app.api.course_access_activation_api import (
    router as course_access_activation_router,
)
from app.api.student_assignment_submission_router import (
    router as student_assignment_submission_router,
)
from app.api.student_assignment_result_router import (
    router as student_assignment_result_router,
)
from app.api.student_assignment import router as student_assignment_router
from app.api.assignment_api import router as assignment_api_router
from app.api.ai_evaluate_assignment_api import router as ai_evaluate_assignment_router
from app.api.assignment_deadline_api import router as assignment_deadline_router
from app.api.live_class_api import router as live_class_api_router
from app.api.live_class_join_router import router as live_class_join_router
from app.api.livekit_webhook_router import router as livekit_webhook_router
app = FastAPI(title="AI Powered Education Tutoring App")
from app.api.student_live_class_router import router as student_live_class_router
from app.api.live_classroom_hub_router import router as live_classroom_hub_router
from app.api.teacher_notification_router import router as teacher_notification_router
from app.api.notification_router import router as notification_router
from app.api.group_router import router as group_router
from app.api.student_analytics_routes import router as student_analytics_router
from app.api.teacher_classes_router import router as teacher_classes_router
from app.api.teacher_class_student_api import router as teacher_class_student_api

from app.api.teacher_student_analytics_api import router as teacher_student_analytics_router
from app.api.student_performance_router import (
    router as student_performance_router,
)
from app.api.parent_report_router import router as parent_report_router
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start the live-class reminder scheduler
    start_reminder_scheduler()
    start_class_started_scheduler()

    try:
        yield
    finally:
        # Stop the scheduler when the application shuts down
        stop_reminder_scheduler()
        stop_class_started_scheduler()


app = FastAPI(
    title="AI Powered Education Tutoring App",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# JSON list endpoints (courses, users, curriculum) compress to a fraction of
# their size. minimum_size skips tiny bodies where the header overhead and the
# CPU cost outweigh the saving.
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def no_store_api_responses(request, call_next):
    """Keep authenticated API responses out of every browser cache.

    Without this the back button can re-render a page from a bfcache/disk copy
    of a response that was fetched while the user was still logged in.
    Uploaded files under /uploads keep their normal caching.
    """
    response = await call_next(request)

    if not request.url.path.startswith("/uploads"):
        response.headers["Cache-Control"] = (
            "no-store, no-cache, must-revalidate, private"
        )
        response.headers["Pragma"] = "no-cache"

    return response


app.include_router(auth_routes.router)
app.include_router(phone_router)
app.include_router(otp_router)
app.include_router(auth_login)
app.include_router(captcha_router)
app.include_router(dropdown_router)
app.include_router(admin_rbca.router)
app.include_router(admin_manage_user.router)
app.include_router(student_router)
app.include_router(teacher_router)
app.include_router(parent_profile_router)
app.include_router(parent_report_router)
app.mount("/uploads", StaticFiles(directory=str(BASE_DIR / "uploads")), name="uploads")
app.include_router(course_router)
app.include_router(teacher_routers)
app.include_router(teacher_class_student_api)
app.include_router(group_router)
app.include_router(teacher_notification_router)
app.include_router(notification_router)
app.include_router(lesson_router)
app.include_router(ai_tutor_router)
app.include_router(student_course_access_router)
app.include_router(course_builder_overview_router)
app.include_router(course_builder_intended_learners_router)
app.include_router(course_builder_course_structure_router)
app.include_router(course_builder_captions_router)
app.include_router(course_builder_landing_page_router)
app.include_router(course_builder_accessibility_router)
app.include_router(course_builder_pricing_router)
app.include_router(course_builder_promotions_router)
app.include_router(course_builder_messages_router)
app.include_router(adaptive_learning_router)
app.include_router(film_edit_router)
app.include_router(skill_gap_router)
app.include_router(course_builder_curriculum_router)
app.include_router(learning_path_router)
app.include_router(student_learning_progress_router)
app.include_router(ai_recommendation_router)
app.include_router(student_progress_router)
app.include_router(ai_course_recommendation_router)
app.include_router(student_video_router)
app.include_router(file_management_router)
app.include_router(assessment_question_router)
app.include_router(payment_router)
app.include_router(payment_webhook_router)
app.include_router(invoice_router)
app.include_router(browse_courses_router)
app.include_router(student_assessment_result_router)
app.include_router(student_overdue_assessment_router)
app.include_router(student_assignment_overdue_router)
app.include_router(assessment_router)
app.include_router(manual_evaluation_router)
app.include_router(address_router)
app.include_router(course_purchase_router)
app.include_router(student_assessment_router)
app.include_router(student_assessment_completed_router)
app.include_router(assessment_evaluation_router)
app.include_router(student_assignment_submission_router)
app.include_router(student_assignment_result_router)
app.include_router(student_assignment_router)
app.include_router(assignment_api_router)
# Seeding must never crash app startup — a failed seed (e.g. a subject still exists)
app.include_router(course_access_activation_router)
app.include_router(ai_evaluate_assignment_router)
app.include_router(assignment_deadline_router)
app.include_router(student_analytics_router)
app.include_router(teacher_classes_router)

app.include_router(
    live_class_api_router,
    prefix="/v1",
)
app.include_router(
    live_class_join_router,
    prefix="/v1",
)
app.include_router(
    livekit_webhook_router,
    prefix="/v1",
)
app.include_router(
    live_classroom_hub_router,
    prefix="/v1",
)
app.include_router(student_live_class_router)

app.include_router(teacher_student_analytics_router)
app.include_router(student_performance_router)
# Seeding must never crash app startup — a failed seed (e.g. a subject still
# referenced by a course) should log and let the server come up anyway.
for _seed in (
    seed_countries,
    seed_roles,
    seed_subjects,
    seed_permissions,
    create_admin,
    seed_course_categories,
):
    try:
        _seed()
    except Exception as _seed_error:
        print(f"Seeding step {_seed.__name__} failed (continuing): {_seed_error}")




@app.get("/")
def root():
    return {"message": "AI Powered Education Tutoring App is running."}

