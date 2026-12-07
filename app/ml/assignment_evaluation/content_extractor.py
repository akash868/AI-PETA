from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

from app.ml.assignment_evaluation.schemas import AttachmentContent


class AssignmentContentExtractor:
    """Extract and normalize text from uploaded assignment files."""

    TEXT_EXTENSIONS = {
        ".txt",
        ".md",
        ".csv",
        ".json",
        ".py",
        ".java",
        ".js",
        ".html",
        ".css",
    }

    IMAGE_EXTENSIONS = {
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".bmp",
        ".tiff",
    }

    def process(
        self,
        student_comment: str | None,
        attachments: list[AttachmentContent],
    ) -> str:
        sections: list[str] = []

        if student_comment and student_comment.strip():
            sections.append(
                "### Student Comment\n"
                + self.clean_text(student_comment)
            )

        for attachment in attachments:
            extracted = attachment.extracted_text or self.extract(attachment)
            attachment.extracted_text = self.clean_text(extracted)
            sections.append(
                f"### Attached File: {attachment.file_name}\n"
                f"{attachment.extracted_text}"
            )

        return "\n\n".join(section for section in sections if section).strip()

    def extract(self, attachment: AttachmentContent) -> str:
        suffix = Path(attachment.file_name or "").suffix.lower()
        mime_type = attachment.mime_type or ""
        data = attachment.file_bytes or b""

        if suffix in self.TEXT_EXTENSIONS or mime_type.startswith("text/"):
            return data.decode("utf-8", errors="replace")

        if suffix == ".pdf" or mime_type == "application/pdf":
            return self._extract_pdf(data)

        if (
            suffix == ".docx"
            or mime_type
            == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ):
            return self._extract_docx(data)

        if suffix in self.IMAGE_EXTENSIONS or mime_type.startswith("image/"):
            return (
                "[Image submission received. OCR is not configured in this "
                "environment, so only file presence could be evaluated.]"
            )

        return f"[Unsupported file type for text extraction: {attachment.file_name}]"

    @staticmethod
    def clean_text(text: str) -> str:
        if not text:
            return ""

        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        normalized = re.sub(r"\n{3,}", "\n\n", normalized)
        normalized = re.sub(r"[ \t]+", " ", normalized)
        return normalized.strip()

    @staticmethod
    def _extract_pdf(data: bytes) -> str:
        if not data:
            return ""

        try:
            import pypdf
        except ImportError:
            return "[PDF text extraction unavailable: pypdf is not installed.]"

        try:
            reader = pypdf.PdfReader(io.BytesIO(data))
            pages = []

            for index, page in enumerate(reader.pages, start=1):
                text = page.extract_text() or ""
                if text.strip():
                    pages.append(f"--- Page {index} ---\n{text}")

            if pages:
                return "\n\n".join(pages).strip()

            return (
                "[No extractable text found in PDF. The file may be "
                "scanned or image-only, so OCR is required before AI "
                "evaluation can grade the answer accurately.]"
            )
        except Exception as exc:
            return f"[PDF text extraction failed: {exc}]"

    @staticmethod
    def _extract_docx(data: bytes) -> str:
        if not data:
            return ""

        try:
            import docx

            from docx.table import Table
            from docx.text.paragraph import Paragraph

            document = docx.Document(io.BytesIO(data))
            paragraphs = []

            # Body order matters: answers typed into a table must stay
            # under the question they belong to.
            for child in document.element.body.iterchildren():
                if child.tag.endswith("}p"):
                    text = Paragraph(child, document).text
                    if text.strip():
                        paragraphs.append(text)
                elif child.tag.endswith("}tbl"):
                    for row in Table(child, document).rows:
                        row_text = " | ".join(
                            cell.text.strip()
                            for cell in row.cells
                            if cell.text.strip()
                        )
                        if row_text:
                            paragraphs.append(row_text)

            return "\n".join(paragraphs).strip()
        except Exception:
            return AssignmentContentExtractor._extract_docx_xml(data)

    @staticmethod
    def _extract_docx_xml(data: bytes) -> str:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                xml_content = archive.read("word/document.xml")

            tree = ET.fromstring(xml_content)
            text_nodes = tree.iter(
                "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"
            )
            return "\n".join(
                node.text.strip()
                for node in text_nodes
                if node.text and node.text.strip()
            )
        except Exception as exc:
            return f"[DOCX text extraction failed: {exc}]"
