import json
import os

from dotenv import load_dotenv
from openai import OpenAI

# Load environment variables

load_dotenv()


class LlamaService:
    """
    Service responsible for communicating with
    Llama through an OpenAI-compatible API.
    """

    def __init__(self):

        # Load configuration

        base_url = os.getenv("LLAMA_BASE_URL")
        api_key = os.getenv("LLAMA_API_KEY")
        model = os.getenv("LLAMA_MODEL")

        # Validate configuration

        if not base_url:
            raise RuntimeError(
                "LLAMA_BASE_URL is not configured."
            )

        if not api_key:
            raise RuntimeError(
                "LLAMA_API_KEY is not configured."
            )

        if not model:
            raise RuntimeError(
                "LLAMA_MODEL is not configured."
            )

        # Debug information

        print(
            "Llama Base URL:",
            base_url,
        )

        print(
            "Llama Model:",
            model,
        )

        print(
            "Llama API Key Loaded:",
            bool(api_key),
        )

        # OpenAI-compatible client

        self.client = OpenAI(
            base_url=base_url,
            api_key=api_key,
        )

        self.model = model

    # COURSE RECOMMENDATION

    def recommend_courses(
        self,
        student: dict,
        learning_history: dict,
        courses: list[dict],
    ) -> dict:

        # System Prompt

        system_prompt = """
You are an AI course recommendation engine
for an online learning platform.

Your task is to recommend the most relevant
EXISTING courses for a student.

IMPORTANT RULES:

1. Recommend ONLY courses provided in
   candidate_courses.

2. Never invent a course.

3. Never invent a course_id.

4. Every course_id in the response MUST
   exactly match a course_id from
   candidate_courses.

5. Base recommendations on THREE signals,
   in this order of importance:

   a) Assessment performance
      (learning_history.subject_performance,
      weak_topics, strong_topics,
      recent_assessments):
      - Prefer courses that strengthen weak
        subjects and weak topics.
      - For strong subjects, prefer the next
        difficulty level to keep the student
        challenged.

   b) Enrolled course progress
      (learning_history.enrolled_courses):
      - Prefer courses that continue or extend
        subjects the student is actively
        studying or has completed.
      - After a COMPLETED course, suggest a
        logical next step (same subject,
        same or next level).
      - Do not push more courses in a subject
        the student DROPPED unless it is a
        weak subject that needs support.

   c) Learning interests (student.interests),
      plus grade and preferred learning style.

6. Use learning_history.target_level as the
   preferred difficulty. If it is null, choose
   difficulty from the student's grade.
   Never recommend ADVANCED courses in a weak
   subject.

7. Each candidate has a match_score and
   match_signals computed from the data above.
   Use them as a strong hint, but you may
   re-rank based on the full context.

8. Consider each candidate course's title,
   description, level, subjects and topics.

9. The reason MUST mention the concrete
   signal that drove the recommendation
   (e.g. a low score in a subject, a course
   the student completed, an interest).
   Never mention raw match_score numbers.

10. Consider the student's preferred learning
    style when writing the reason, where
    relevant.

11. For young students, avoid recommending
    advanced courses unless they are clearly
    appropriate.

12. If there is no perfect match, recommend the
    closest available courses.

13. Do not return an empty list when reasonable
    candidate courses are available.

14. Recommend at most 5 courses.

15. Priority must be an integer from 1 to 5.

16. Priority 1 means the most relevant course.

17. Give a short, student-friendly reason for
    every recommendation. The reason is shown
    directly to the student, so address them
    as "you" / "your" (e.g. "Builds on your
    interest in Computer Science"). Never
    refer to "the student" in the reason.

18. Return JSON only.

19. Do not include explanations outside the
    JSON object.

Required response format:

{
    "recommendations": [
        {
            "course_id": "existing-course-id",
            "reason": "Short explanation",
            "priority": 1
        }
    ]
}

If there are no courses available at all,
return:

{
    "recommendations": []
}
"""

        # Build model input

        payload = {
            "student": student,
            "learning_history": learning_history,
            "candidate_courses": courses,
        }

        user_prompt = (
            "Recommend the best courses for this "
            "student using the following data.\n\n"
            + json.dumps(
                payload,
                indent=2,
                default=str,
            )
        )

        # Call Llama

        try:

            response = (
                self.client
                .chat
                .completions
                .create(
                    model=self.model,

                    messages=[
                        {
                            "role": "system",
                            "content": system_prompt,
                        },
                        {
                            "role": "user",
                            "content": user_prompt,
                        },
                    ],

                    temperature=0.2,

                    max_tokens=1000,

                    # Force JSON response
                    response_format={
                        "type": "json_object"
                    },
                )
            )

        except Exception as exc:

            raise RuntimeError(
                f"Failed to communicate with "
                f"Llama: {exc}"
            ) from exc

        # Validate choices

        if not response.choices:

            raise RuntimeError(
                "Llama returned an empty response."
            )

        # Extract content

        content = (
            response
            .choices[0]
            .message
            .content
        )

        if not content:

            raise RuntimeError(
                "Llama returned empty content."
            )

        content = content.strip()

        # Parse JSON

        try:

            result = json.loads(
                content
            )

        except json.JSONDecodeError as exc:

            raise RuntimeError(
                "Llama returned invalid JSON: "
                f"{content}"
            ) from exc

        # Validate response type

        if not isinstance(
            result,
            dict,
        ):

            raise RuntimeError(
                "Llama response must be "
                "a JSON object."
            )

        # Get recommendations

        recommendations = (
            result.get(
                "recommendations"
            )
        )

        if recommendations is None:

            raise RuntimeError(
                "Llama response does not contain "
                "'recommendations'."
            )

        # Validate recommendations type

        if not isinstance(
            recommendations,
            list,
        ):

            raise RuntimeError(
                "'recommendations' must be "
                "a list."
            )

        # Validate individual recommendations

        validated = []

        for item in recommendations:

            if not isinstance(
                item,
                dict,
            ):
                continue

            course_id = item.get(
                "course_id"
            )

            reason = item.get(
                "reason"
            )

            priority = item.get(
                "priority"
            )

            # Course ID is required
            if not course_id:
                continue

            # Reason is required
            if not reason:
                reason = (
                    "Recommended based on "
                    "your learning profile."
                )

            # Validate priority
            try:

                priority = int(
                    priority
                )

            except (
                TypeError,
                ValueError,
            ):

                priority = (
                    len(validated) + 1
                )

            # Keep priority between 1 and 5
            priority = max(
                1,
                min(
                    priority,
                    5,
                ),
            )

            validated.append(
                {
                    "course_id": str(
                        course_id
                    ),
                    "reason": str(
                        reason
                    ),
                    "priority": priority,
                }
            )

        # Maximum 5 recommendations

        validated = validated[:5]

        # Return normalized result

        return {
            "recommendations": validated
        }
