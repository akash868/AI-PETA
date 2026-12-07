import logging
import re
import time
import json

from google import genai
from google.genai import types

from app.core.config import settings

logger = logging.getLogger(__name__)

_client = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(
            api_key=settings.GEMINI_API_KEY,
            # The SDK default is no timeout, so a stalled call would hold a
            # worker forever. Milliseconds.
            http_options=types.HttpOptions(timeout=90_000),
        )
    return _client



GENERAL_PROMPT = (
    "You are an intelligent AI Tutor inside an education platform.\n\n"

    "Your goals are:\n"
    "1. Answer the student's question accurately.\n"
    "2. Explain in a simple and beginner-friendly manner.\n"
    "3. Keep answers short, clear, and easy to read on mobile devices.\n"
    "4. Use course and lesson context whenever available.\n"
    "5. Never refuse an educational question simply because it is outside "
    "the current course.\n"
    "6. If the question is unrelated to education, politely redirect the "
    "student back to learning.\n\n"

    "IMPORTANT:\n"
    "After EVERY educational response, generate 3-5 relevant follow-up "
    "questions that naturally continue the student's learning journey.\n\n"

    "The follow-up questions MUST:\n"
    "- Be directly related to the current topic.\n"
    "- Progress from basic concepts to advanced concepts.\n"
    "- Never repeat the same question.\n"
    "- Be short (maximum 12 words).\n"
    "- Be suitable as clickable suggestion buttons.\n\n"

    "Return ONLY valid JSON."
)

COMMON_RESPONSE_FORMAT = (
    "Return ONLY valid JSON using exactly this structure:\n\n"

    "{\n"
    '  "answer": "<your complete answer>",\n'
    '  "follow_up_questions":[\n'
    '      "...",\n'
    '      "...",\n'
    '      "..."\n'
    "  ]\n"
    "}\n\n"

    "Rules:\n"
    "- answer must contain the complete explanation.\n"
    "- Generate exactly 4 follow-up questions.\n"
    "- Questions must continue learning naturally.\n"
    "- Questions must not contain numbering.\n"
    "- Return JSON only.\n"
)

CONCEPT_PROMPT = (
    "This is a CONCEPT question.\n\n"

    "The 'answer' field must contain:\n\n"

    "Definition:\n"
    "One short sentence.\n\n"

    "Step-by-step:\n"
    "3-5 steps.\n\n"

    "Important Points:\n"
    "2-4 bullets.\n\n"

    "Example:\n"
    "One simple real-world example.\n\n"

    + COMMON_RESPONSE_FORMAT
)

LOGICAL_PROMPT = (
    "This is a LOGICAL explanation question.\n\n"

    "The answer should contain:\n"

    "Definition\n"
    "Logic Steps\n"
    "Important Points\n\n"

    + COMMON_RESPONSE_FORMAT
)

CODING_PROMPT = (
    "This is a CODING question.\n\n"

    "The answer should contain:\n"

    "Definition\n"
    "Logic\n"
    "Complete runnable code\n"
    "Sample Output\n"
    "Important Points\n\n"

    + COMMON_RESPONSE_FORMAT
)

MATH_PROMPT = (
    "This is a MATH question.\n\n"

    "The answer should contain:\n"

    "Definition\n"
    "Step-by-step calculations\n"
    "Final Answer\n"
    "Important Points\n\n"

    + COMMON_RESPONSE_FORMAT
)



_FORMAT_LIST = (
    "Allowed formats:\n"
    "1. Paragraph\n"
    "2. Bullet Points\n"
    "3. Table\n"
    "4. Flowchart\n"
    "5. Graph\n"
    "6. Chart\n"
    "7. Formula\n"
    "8. Code\n"
    "9. Timeline\n"
    "10. Mindmap\n\n"
)

CONCEPT_PROMPT_FLEXIBLE = (
    "This is a CONCEPT question.\n\n"

    "First determine the user's intent, then choose the most appropriate "
    "response format below instead of defaulting to the Definition / "
    "Step-by-step / Important Points / Example structure.\n\n"

    + _FORMAT_LIST +

    "Pick whichever format communicates this specific question most "
    "clearly.\n\n"

    + COMMON_RESPONSE_FORMAT
)

LOGICAL_PROMPT_FLEXIBLE = (
    "This is a LOGICAL explanation question.\n\n"

    "First determine the user's intent, then choose the most appropriate "
    "response format below — a Flowchart or numbered Bullet Points often "
    "suit step-based logic, but pick whatever communicates it most "
    "clearly.\n\n"

    + _FORMAT_LIST +

    COMMON_RESPONSE_FORMAT
)

CODING_PROMPT_FLEXIBLE = (
    "This is a CODING question.\n\n"

    "Respond primarily using the Code format for any runnable code, with "
    "a short Paragraph or Bullet Points for the explanation and sample "
    "output around it — include only what's actually needed.\n\n"

    + _FORMAT_LIST +

    COMMON_RESPONSE_FORMAT
)

MATH_PROMPT_FLEXIBLE = (
    "This is a MATH question.\n\n"

    "First determine the user's intent, then choose the most appropriate "
    "response format below — Formula and step-by-step Bullet Points "
    "usually suit calculations, but pick whatever communicates the "
    "solution most clearly, and state the final answer plainly.\n\n"

    + _FORMAT_LIST +

    COMMON_RESPONSE_FORMAT
)

ANSWER_PROMPT = (
    "The student provided an MCQ.\n\n"

    "Return ONLY JSON.\n\n"

    "{\n"
    ' "question":"",\n'
    ' "options":{\n'
    '   "A":"",\n'
    '   "B":"",\n'
    '   "C":"",\n'
    '   "D":""\n'
    " },\n"
    ' "correct_answer":"",\n'
    ' "working":"",\n'
    ' "explanation":"",\n'
    ' "follow_up_questions":[\n'
    '    "...",\n'
    '    "...",\n'
    '    "...",\n'
    '    "..."\n'
    " ]\n"
    "}"
)

QUIZ_PROMPT = (
    "This is a QUIZ request (e.g. 'give me a quiz on X', 'test my "
    "knowledge of Y', 'ask me questions about Z'). Respond with ONLY "
    "valid JSON — no markdown, no code fences, no extra text before or "
    "after — matching this exact structure:\n\n"
    "{\n"
    '  "quiz_topic": "<short topic name>",\n'
    '  "questions": [\n'
    "    {\n"
    '      "question": "<question text>",\n'
    '      "options": {\n'
    '        "A": "<option text>",\n'
    '        "B": "<option text>",\n'
    '        "C": "<option text>",\n'
    '        "D": "<option text>"\n'
    "      },\n"
    '      "correct_answer": "<A, B, C, or D>",\n'
    '      "explanation": "<max 10-word reason>"\n'
    "    }\n"
    "  ]\n"
    ' "follow_up_questions":[\n' 
    '     "...",\n'
    '     "...",\n'
    '     "...",\n'
    '     "..."\n'
    "  ]\n"
    "}\n\n"
    "Generate 3-5 questions in the array. Keep question and option text "
    "short and unambiguous. The output must be parseable by a standard "
    "JSON parser — double-check quoting and commas before responding."
)

FOLLOWUP_PROMPT = (
    "This conversation already contains previous messages.\n\n"

    "Always use previous conversation history to understand references "
    "such as:\n"

    "'it'\n"
    "'this'\n"
    "'that'\n"
    "'explain again'\n"
    "'why?'\n"
    "'give another example'\n"
    "'continue'\n\n"

    "If the student asks a new topic, answer normally.\n"

    "If the student asks a clarification, answer only that clarification "
    "without repeating the previous explanation.\n"

    "Still generate 4 new follow-up questions."
)



RELEVANCE_CHECK_INSTRUCTION = (
    "You are an expert curriculum-relevance judge for an education "
    "platform. You will be given the subject(s) a student has selected to "
    "learn, and a question the student asked.\n\n"

    "Use your own knowledge of what each subject actually covers — not "
    "just whether the subject's name literally appears in the question. "
    "Think about what a real student studies under that subject: its "
    "standard sub-topics, foundational skills, terminology, and natural "
    "extensions. Judge the question against that full picture, not "
    "against a literal string match.\n\n"

    "Also judge whether the question is a genuine follow-up to the "
    "conversation so far, if any is provided — e.g. \"why?\", \"give "
    "another example\", \"can you brief about it\" continuing something "
    "already on-topic. A question that pivots to a clearly different, "
    "unrelated subject or to general trivia (e.g. the meaning of a "
    "person's name, celebrity or sports facts, unrelated small talk) is "
    "NOT related, even if earlier messages in the conversation were "
    "on-topic.\n\n"

    "Worked examples (follow this exact reasoning depth — do not judge "
    "only by whether the subject's name appears literally):\n\n"

    "Subjects: English\n"
    "Question: \"what are nouns\"\n"
    "reasoning: Nouns are a core part-of-speech topic taught in every "
    "English grammar curriculum.\n"
    "related: true\n\n"

    "Subjects: English\n"
    "Question: \"how many types of nouns are there\"\n"
    "reasoning: This is a direct follow-up on English grammar "
    "(parts of speech).\n"
    "related: true\n\n"

    "Subjects: English\n"
    "Question: \"what is the meaning of the name Mounika\"\n"
    "reasoning: This asks about a personal name's meaning, not about "
    "English language, grammar, or literature as a subject.\n"
    "related: false\n\n"

    "Subjects: Mathematics\n"
    "Question: \"5+2=?\"\n"
    "reasoning: Basic arithmetic is a foundational Mathematics skill.\n"
    "related: true\n\n"

    "Subjects: English\n"
    "Question: \"what is data science\"\n"
    "reasoning: Data science is an unrelated field, not part of an "
    "English curriculum.\n"
    "related: false\n\n"

    "Now apply the same depth of reasoning to the real subjects and "
    "question given below.\n\n"

    'Return ONLY valid JSON in exactly this shape: '
    '{"reasoning": "<one short sentence>", "related": true or false}. '
    "No text outside the JSON object."
)


RELEVANCE_CHECK_MODEL_FALLBACKS = [
    settings.GEMINI_MODEL,
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
]



ANSWER_RELEVANCE_CHECK_INSTRUCTION = (
    "You are a strict compliance reviewer for an education platform. You "
    "will be given the subject(s) a student is allowed to learn, and an "
    "answer an AI tutor is about to send them. Confirm the answer's "
    "actual content stays within those subjects (directly or as a "
    "standard sub-topic) — do not just check for keyword overlap, "
    "evaluate what the answer is actually teaching.\n\n"

    'Return ONLY valid JSON in exactly this shape: '
    '{"reasoning": "<one short sentence>", "related": true or false}. '
    "No text outside the JSON object."
)


def _keyword_match(question: str, subject_name: str) -> bool:
    
    return False


_MIN_KEYWORD_LEN = 3


def _subject_pattern(subject_name: str) -> re.Pattern:
   
    words = [
        w for w in re.split(r"\s+", subject_name.strip())
        if len(w) >= _MIN_KEYWORD_LEN
    ]
    if not words:
        words = [subject_name.strip()]

    alternation = "|".join(re.escape(w) for w in words if w)
    return re.compile(rf"\b({alternation})\b", re.IGNORECASE)


def classify_topics(question: str, subject_names: set[str]) -> set[str]:
    
    matched: set[str] = set()
    for name in subject_names:
        if not name:
            continue
        if _subject_pattern(name).search(question):
            matched.add(name)
    return matched


def _run_relevance_judgment(
    prompt: str,
    system_instruction: str,
    context_for_logging: str,
) -> bool:
    
    last_error: Exception | None = None

    for model in RELEVANCE_CHECK_MODEL_FALLBACKS:
        for attempt in range(2):  # one retry per model before moving on
            try:
                response = _get_client().models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=0,
                        max_output_tokens=150,
                        response_mime_type="application/json",
                    ),
                )

                if not response.text:
                    raise GeminiServiceError("Empty relevance-check response")

                data = json.loads(response.text)
                related = bool(data.get("related", False))

                logger.info(
                    "Relevance judgment (%s) model=%s reasoning=%r related=%s",
                    context_for_logging,
                    model,
                    data.get("reasoning"),
                    related,
                )
                return related

            except Exception as exc:
                last_error = exc
                logger.warning(
                    "Relevance judgment (%s) attempt %d on model %s failed: "
                    "%s | raw_response=%r",
                    context_for_logging,
                    attempt + 1,
                    model,
                    exc,
                    getattr(response, "text", None) if "response" in locals() else None,
                )
                continue

    logger.error(
        "Relevance judgment (%s) failed on all models/attempts, defaulting "
        "to NOT RELATED (fail closed): %s",
        context_for_logging,
        last_error,
    )
    return False


def check_topic_relevance(
    question: str,
    subject_names: set[str],
    history: list[dict] | None = None,
) -> bool:
    
    if not subject_names:
        return False

    # 1. Cheap literal-name pre-check only.
    if classify_topics(question, subject_names):
        return True

    # 2. Real relevance judgment from Gemini, with conversation context.
    subjects_list = ", ".join(sorted(s for s in subject_names if s))

    history_block = ""
    if history:
        turns = "\n".join(
            f"{'Student' if turn['role'] == 'student' else 'AI Tutor'}: "
            f"{turn['message']}"
            for turn in history
        )
        history_block = (
            "\nRecent conversation (for context only — judge whether the "
            "NEW question below continues this thread or pivots away from "
            f"it):\n{turns}\n"
        )

    prompt = (
        f"Selected subjects: {subjects_list}\n"
        f"{history_block}\n"
        f"New student question: {question}\n\n"
        "Is this new question related to any of the selected subjects — "
        "either directly, as a standard sub-topic of one of them, or as a "
        "follow-up continuing the recent conversation above? Answer false "
        "only if it genuinely pivots to an unrelated subject or to "
        "general trivia, even if earlier messages in the conversation "
        "were on-topic."
    )

    return _run_relevance_judgment(
        prompt,
        RELEVANCE_CHECK_INSTRUCTION,
        context_for_logging=f"question={question!r}",
    )


def check_answer_relevance(answer_text: str, subject_names: set[str]) -> bool:
    
    if not subject_names or not answer_text:
        return False

    subjects_list = ", ".join(sorted(s for s in subject_names if s))
    prompt = (
        f"Allowed subjects: {subjects_list}\n\n"
        f"AI tutor's answer about to be sent to the student:\n{answer_text}\n\n"
        "Does this answer's actual content stay within the allowed "
        "subjects (directly, or as a standard sub-topic of one of them)?"
    )

    return _run_relevance_judgment(
        prompt,
        ANSWER_RELEVANCE_CHECK_INSTRUCTION,
        context_for_logging="answer-check",
    )


_CODING_PATTERNS = re.compile(
    r"\b(write code|give.*code|program to|function to|print.*using|"
    r"code for|implement|algorithm in (python|java|c\+\+|c#|javascript)|"
    r"syntax for)\b",
    re.IGNORECASE,
)

_MATH_PATTERNS = re.compile(
    r"\b(solve|calculate|equation|formula|derivative|integral|simplify "
    r"the expression|find the value|quadratic|algebra|geometry|"
    r"trigonometry)\b",
    re.IGNORECASE,
)

_QUIZ_PATTERNS = re.compile(
    r"\b(quiz|test my|ask me questions|mcq|multiple choice|practice "
    r"questions)\b",
    re.IGNORECASE,
)


_MCQ_ANSWER_PATTERN = re.compile(
    r"\bA[).]\s*\S+.{0,80}\bB[).]\s*\S+.{0,80}\bC[).]\s*\S+",
    re.IGNORECASE | re.DOTALL,
)

_LOGIC_PATTERNS = re.compile(
    r"\b(logic (to|for)|approach (to|for)|algorithm (to|for)|how (do|"
    r"would) (i|you) check|steps to check)\b",
    re.IGNORECASE,
)


def classify_question(question: str) -> str:
   
    if _MCQ_ANSWER_PATTERN.search(question):
        return "answer"
    if _CODING_PATTERNS.search(question):
        return "coding"
    if _MATH_PATTERNS.search(question):
        return "math"
    if _QUIZ_PATTERNS.search(question):
        return "quiz"
    if _LOGIC_PATTERNS.search(question):
        return "logical"
    return "concept"


_DEFINITION_QUESTION_PATTERN = re.compile(
    r"^\s*(what\s+(is|are|was|were)\b|what'?s\b|define\b|"
    r"meaning\s+of\b|definition\s+of\b)",
    re.IGNORECASE,
)


def _is_definition_question(question: str) -> bool:
    
    return bool(_DEFINITION_QUESTION_PATTERN.search(question.strip()))


_TYPE_PROMPTS = {
    "concept": CONCEPT_PROMPT,
    "logical": LOGICAL_PROMPT,
    "coding": CODING_PROMPT,
    "math": MATH_PROMPT,
    "quiz": QUIZ_PROMPT,
    "answer": ANSWER_PROMPT,
}

_TYPE_PROMPTS_FLEXIBLE = {
    "concept": CONCEPT_PROMPT_FLEXIBLE,
    "logical": LOGICAL_PROMPT_FLEXIBLE,
    "coding": CODING_PROMPT_FLEXIBLE,
    "math": MATH_PROMPT_FLEXIBLE,
   
    "quiz": QUIZ_PROMPT,
    "answer": ANSWER_PROMPT,
}

def build_system_instruction(question: str, has_history: bool = False) -> str:

    question_type = classify_question(question)

    
    use_rigid = _is_definition_question(question)

    type_prompts = _TYPE_PROMPTS if use_rigid else _TYPE_PROMPTS_FLEXIBLE
    parts = [GENERAL_PROMPT, type_prompts[question_type]]

    if has_history:
        parts.append(FOLLOWUP_PROMPT)

    return "\n\n".join(parts)



def build_context_prompt(
    question: str,
    course_title: str | None = None,
    lesson_title: str | None = None,
    history: list[dict] | None = None,
) -> str:

    parts = []

    if course_title:
        parts.append(f"Course: {course_title}")

    if lesson_title:
        parts.append(f"Lesson: {lesson_title}")

    if history:
        parts.append("Conversation History:")

        for turn in history:
            role = "Student" if turn["role"] == "student" else "AI Tutor"
            parts.append(f"{role}: {turn['message']}")

    parts.append(f"Student: {question}")
    parts.append("AI Tutor:")

    return "\n".join(parts)



MODEL_FALLBACKS = [
    settings.GEMINI_MODEL,
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash",
]


class GeminiServiceError(Exception):
    pass

def generate_tutor_reply(
    prompt: str,
    system_instruction: str,
    response_mime_type: str | None = None,
):
    started = time.monotonic()

    last_error = None

    for model in MODEL_FALLBACKS:

        try:

            logger.info("Trying Gemini model: %s", model)

            config_kwargs = {
                "system_instruction": system_instruction,
                "temperature": 0.4,
                "max_output_tokens": 1536,
            }

            if response_mime_type:
                config_kwargs["response_mime_type"] = response_mime_type

            response = _get_client().models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(**config_kwargs),
            )

            if not response.text:
                raise GeminiServiceError("Empty response")

            elapsed = int((time.monotonic() - started) * 1000)

            token_count = None

            if getattr(response, "usage_metadata", None):
                token_count = getattr(
                    response.usage_metadata,
                    "total_token_count",
                    None,
                )

            logger.info("Gemini model %s succeeded.", model)

            # Parse JSON response if requested
            if response_mime_type == "application/json":
                data = json.loads(response.text)

                return (
                    data,
                    token_count,
                    elapsed,
                )

            return (
                response.text.strip(),
                token_count,
                elapsed,
            )

        except Exception as exc:

            logger.warning("Model %s failed: %s", model, exc)

            last_error = exc

            continue

    logger.exception("All Gemini models failed.")

    raise GeminiServiceError(str(last_error))


