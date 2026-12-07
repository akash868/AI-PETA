from enum import Enum, StrEnum

class OTPChannel(str, Enum):
    EMAIL = "email"
    SMS = "sms"

class OTPType(str, Enum):
    REGISTRATION = "registration"
    PASSWORD_RESET = "password_reset"


class SecurityQuestion(str, Enum):
    FAVORITE_FOOD = "favorite_food"
    FAVORITE_COUNTRY = "favorite_country"
    FAVORITE_SPORT = "favorite_sport"
     



class GradeLevel(StrEnum):
    GRADE_1 = "Grade 1"
    GRADE_2 = "Grade 2"
    GRADE_3 = "Grade 3"
    GRADE_4 = "Grade 4"
    GRADE_5 = "Grade 5"
    GRADE_6 = "Grade 6"
    GRADE_7 = "Grade 7"
    GRADE_8 = "Grade 8"
    GRADE_9 = "Grade 9"
    GRADE_10 = "Grade 10"
    UNIVERSITY_1 = "1st year university"
    UNIVERSITY_2 = "2nd year university"
    UNIVERSITY_3 = "3rd year university"
    UNIVERSITY_4 = "4th year university"
    GRADUATE = "Graduate studies"
    ADULT = "Adult learner"
    OTHER = "Other"


class LearningInterest(str, Enum):
    MATHEMATICS = "Mathematics"
    SCIENCE = "Science"
    CODING = "Coding"
    ARTIFICIAL_INTELLIGENCE = "Artificial Intelligence"
    HISTORY = "History"


class LearningStyle(str, Enum):
    VIDEO_LEARNING = "Video Learning"
    READING = "Reading"
    INTERACTIVE_QUIZ = "Interactive Quiz"


class YearsOfExperience(str, Enum):
    ONE_YEAR = "1 Year"
    TWO_YEARS = "2 Years"
    THREE_YEARS = "3 Years"
    FOUR_YEARS = "4 Years"
    FIVE_YEARS = "5 Years"
    SIX_TO_TEN_YEARS = "6-10 Years"
    TEN_PLUS_YEARS = "10+ Years"


class CourseBuilderStep(str, Enum):
    LANDING_PAGE = "Landing Page"
    INTENDED_LEARNERS = "Intended Learners"
    COURSE_STRUCTURE = "Course Structure"
    FILM_EDIT = "Film & Edit"
    CURRICULUM = "Curriculum"
    CAPTIONS = "Captions"
    ACCESSIBILITY = "Accessibility"
    PRICING = "Pricing"
    PROMOTIONS = "Promotions"
    COURSE_MESSAGES = "Course Messages"


class CourseBuilderStatus(str, Enum):
    DRAFT = "Draft"
    UNDER_REVIEW = "Under Review"
    APPROVED = "Approved"
    REJECTED = "Rejected"
    PUBLISHED = "Published"


class LearningItemType(str, Enum):
    LEARNING_OBJECTIVE = "Learning Objective"
    PREREQUISITE = "Prerequisite"
    LEARNING_OUTCOME = "Learning Outcome"


class CourseFormat(str, Enum):
    VIDEO = "Video"
    TEXT = "Text"
    MIXED = "Mixed"
    LIVE = "Live"
    PROJECT = "Project"


class VideoResolution(str, Enum):
    HD_720 = "720p"
    FULL_HD_1080 = "1080p"
    QHD_1440 = "1440p"
    UHD_4K = "2160p"


class CourseLevel(str, Enum):
    BEGINNER = "Beginner"
    INTERMEDIATE = "Intermediate"
    EXPERT = "Expert"
    ALL_LEVELS = "All Levels"


class PricingType(str, Enum):
    FREE = "Free"
    PRICE_9_99 = "$9.99"
    PRICE_19_99 = "$19.99"
    PRICE_29_99 = "$29.99"
    PRICE_49_99 = "$49.99"
    CUSTOM = "Custom"


class LectureContentType(str, Enum):
    VIDEO = "Video"
    ARTICLE = "Article"
    PDF="Pdf"
    QUIZ = "Quiz"

class AIGenerationSource(str, Enum):
    STATIC = "STATIC"
    AI = "AI"    

class LearningActivityType(str, Enum):
    MODULE = "MODULE"
    TOPIC = "TOPIC"
    QUIZ = "QUIZ"
    ASSESSMENT = "ASSESSMENT"
    REVISION = "REVISION"

class LearningActivityStatus(str, Enum):
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"    

class LearningPathStatus(str, Enum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    ARCHIVED = "ARCHIVED"    

class LearningPathItemStatus(str, Enum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    SKIPPED = "SKIPPED"

class AIRecommendationType(str, Enum):
    COURSE = "COURSE"
    TOPIC = "TOPIC"
    LESSON = "LESSON"
    REVISION = "REVISION"
    PRACTICE_QUIZ = "PRACTICE_QUIZ"

class AIRecommendationStatus(str, Enum):
    PENDING = "PENDING"
    VIEWED = "VIEWED"
    ACCEPTED = "ACCEPTED"
    DISMISSED = "DISMISSED"
    EXPIRED = "EXPIRED"
    COMPLETED = "COMPLETED"

class AdaptiveDifficulty(str, Enum):
    BEGINNER = "BEGINNER"
    INTERMEDIATE = "INTERMEDIATE"
    ADVANCED = "ADVANCED"

class SkillGapClassification(str, Enum):
    WEAK = "WEAK"
    DEVELOPING = "DEVELOPING"
    STRONG = "STRONG"

class AINotificationType(str, Enum):
    NEW_RECOMMENDATION = "NEW_RECOMMENDATION"
    LEARNING_PATH_UPDATED = "LEARNING_PATH_UPDATED"
    SKILL_GAP_UPDATED = "SKILL_GAP_UPDATED"
    DIFFICULTY_UPDATED = "DIFFICULTY_UPDATED"
    QUIZ_FEEDBACK = "QUIZ_FEEDBACK"
    LEARNING_ACTIVITY_REMINDER = "LEARNING_ACTIVITY_REMINDER"
    ASSIGNMENT_ASSIGNED= "ASSIGNMENT_ASSIGNED"
    ASSIGNMENT_REMINDER = "ASSIGNMENT_REMINDER"
    ASSIGNMENT_OVERDUE = "ASSIGNMENT_OVERDUE"
    ASSIGNMENT_EVALUATION_RESULT = "ASSIGNMENT_EVALUATION_RESULT"
    ASSIGNMENT_UPCOMING = "ASSIGNMENT_UPCOMING"
    CLASS_SCHEDULED = "CLASS_SCHEDULED"
    CLASS_STARTING_SOON = "CLASS_STARTING_SOON"
    CLASS_STARTED = "CLASS_STARTED"
    CLASS_CANCELLED = "CLASS_CANCELLED"
    CLASS_RESCHEDULED = "CLASS_RESCHEDULED"
    RECORDING_AVAILABLE = "RECORDING_AVAILABLE"
    # Teacher-facing: a student did something in the teacher's course.
    ASSIGNMENT_SUBMITTED = "ASSIGNMENT_SUBMITTED"
    ASSESSMENT_COMPLETED = "ASSESSMENT_COMPLETED"
    STUDENT_ACTIVITY = "STUDENT_ACTIVITY"
    GROUP_CREATED = "GROUP_CREATED"
    GROUP_UPDATED = "GROUP_UPDATED"
    STUDENT_ADDED_TO_GROUP = "STUDENT_ADDED_TO_GROUP"
    STUDENT_REMOVED_FROM_GROUP = "STUDENT_REMOVED_FROM_GROUP"
    GROUP_SCHEDULE_UPDATED = "GROUP_SCHEDULE_UPDATED"
    LEARNING_REPORT_GENERATED = "LEARNING_REPORT_GENERATED"

class AssessmentDifficultyLevel(str, Enum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"                    
