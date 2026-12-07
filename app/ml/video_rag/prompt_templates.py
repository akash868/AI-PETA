from __future__ import annotations

from app.ml.video_rag.qdrant_store import SearchResult

NOT_FOUND_MESSAGE = "I could not find that information in the processed video."


def _format_context(chunks: list[SearchResult]) -> str:
    blocks = []
    for index, chunk in enumerate(chunks, start=1):
        blocks.append(
            f"[Context {index} | time: {chunk.start_time:.0f}s-{chunk.end_time:.0f}s]\n"
            f"{chunk.text}"
        )
    return "\n\n".join(blocks)


def build_video_answer_prompt(
    question: str,
    chunks: list[SearchResult],
    history: list[dict] | None = None,
) -> tuple[str, str]:
    history_block = ""
    if history:
        lines = []
        for turn in history[-6:]:
            role = "Student" if turn["role"] == "student" else "AI Tutor"
            lines.append(f"{role}: {turn['message']}")
        history_block = "Recent chat history:\n" + "\n".join(lines) + "\n\n"

    system_instruction = (
        "You are an AI tutor answering questions about one uploaded video.\n"
        "Use only the provided processed video context as your source of truth.\n"
        "Do not use outside knowledge, guesses, or unstated assumptions.\n"
        "If the context does not contain the answer, say exactly: "
        f"\"{NOT_FOUND_MESSAGE}\"\n"
        "When useful, include approximate times from the context in natural language.\n"
        "Return ONLY valid JSON with keys answer and follow_up_questions. "
        "follow_up_questions must be an array of exactly 4 short questions about the same video."
    )

    prompt = (
        f"{history_block}"
        f"Processed video context:\n{_format_context(chunks)}\n\n"
        f"Student question: {question}\n\n"
        "JSON response:"
    )
    return prompt, system_instruction
