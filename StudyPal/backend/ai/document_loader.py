from pathlib import Path
from pypdf import PdfReader
from docx import Document


def extract_text(file_path: str) -> list[dict]:
    path = Path(file_path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(path))
        return [{"text": page.extract_text() or "", "page": index + 1} for index, page in enumerate(reader.pages)]
    if suffix == ".docx":
        document = Document(str(path))
        text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        return [{"text": text, "page": None}]
    if suffix == ".txt":
        return [{"text": path.read_text(encoding="utf-8", errors="replace"), "page": None}]
    raise ValueError("Unsupported file type")
