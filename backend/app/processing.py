from io import BytesIO
import pymupdf
from docx import Document as WordDocument


def extract(filename: str, data: bytes):
    suffix = filename.rsplit(".", 1)[-1].lower()
    if suffix == "pdf":
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass or len(pdf) > 500:
                raise ValueError("Encrypted or oversized PDF")
            parts = [(p.get_text(), f"Page {i + 1}") for i, p in enumerate(pdf)]
    elif suffix in ("txt", "md"):
        parts = [(data.decode("utf-8"), "Text")]
    elif suffix == "docx":
        import zipfile

        with zipfile.ZipFile(BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 100_000_000:
                raise ValueError("Expanded document too large")
        doc = WordDocument(BytesIO(data))
        parts = [(p.text, f"Paragraph {i + 1}") for i, p in enumerate(doc.paragraphs)]
        parts += [
            (" | ".join(c.text for c in row.cells), "Table")
            for table in doc.tables
            for row in table.rows
        ]
    else:
        raise ValueError("Supported files: PDF, DOCX, TXT, MD")
    if sum(len(t) for t, _ in parts) > 500_000:
        raise ValueError("Extracted document too large")
    segments = []
    for text, location in parts:
        for start in range(0, len(text), 1800):
            chunk = text[start : start + 2000].strip()
            if chunk:
                segments.append({"text": chunk, "location": location})
    if not segments:
        raise ValueError(
            "No readable text. Scanned PDFs require OCR, which is not available yet."
        )
    return segments
