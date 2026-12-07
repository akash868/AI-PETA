from __future__ import annotations

import re

from app.ml.assignment_evaluation.schemas import (
    SimilarityMatch,
    SimilarityOutput,
)


class AssignmentSimilarityDetector:
    def __init__(self, threshold_percentage: float = 75.0) -> None:
        self.threshold_percentage = threshold_percentage

    def compare(
        self,
        target_content: str,
        peer_submissions: list[tuple[str, str, str]],
    ) -> SimilarityOutput:
        matches: list[SimilarityMatch] = []
        highest = 0.0

        for submission_id, student_id, peer_content in peer_submissions:
            similarity = self._similarity_percentage(
                target_content,
                peer_content,
            )
            highest = max(highest, similarity)

            if similarity >= self.threshold_percentage:
                matches.append(
                    SimilarityMatch(
                        submission_id=submission_id,
                        student_id=student_id,
                        similarity_percentage=similarity,
                        overlap_summary=self._overlap_summary(
                            target_content,
                            peer_content,
                        ),
                    )
                )

        return SimilarityOutput(
            highest_similarity_percentage=round(highest, 2),
            threshold_percentage=self.threshold_percentage,
            is_flagged=bool(matches),
            matches=matches,
        )

    def _similarity_percentage(
        self,
        text_a: str,
        text_b: str,
    ) -> float:
        tokens_a = self._tokens(text_a)
        tokens_b = self._tokens(text_b)

        if not tokens_a or not tokens_b:
            return 0.0

        unique_a = set(tokens_a)
        unique_b = set(tokens_b)
        union = unique_a | unique_b

        if not union:
            return 0.0

        return round((len(unique_a & unique_b) / len(union)) * 100, 2)

    @staticmethod
    def _tokens(text: str) -> list[str]:
        return [
            token
            for token in re.findall(r"[a-zA-Z0-9_]+", text.lower())
            if len(token) > 2
        ]

    def _overlap_summary(
        self,
        text_a: str,
        text_b: str,
    ) -> str:
        common = sorted(
            set(self._tokens(text_a)) & set(self._tokens(text_b))
        )

        if not common:
            return "No meaningful keyword overlap detected."

        return "Common keywords: " + ", ".join(common[:15])
