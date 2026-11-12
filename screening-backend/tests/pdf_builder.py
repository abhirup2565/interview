"""Small one-page PDFs with a real text layer, for tests (as in Recruitment's demo data script)."""

import io


def text_pdf(lines: list[str]) -> bytes:
    def esc(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    body = ["BT", "/F1 11 Tf", "72 760 Td"]
    for line in lines:
        body += [f"({esc(line)}) Tj", "0 -16 Td"]
    body.append("ET")
    stream = "\n".join(body).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")  # BytesIO(b"...") would start writing at 0, over the header
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


# A made-up CV (no real person): a machine learning engineer with 6 years of experience.
ASHA_CV = [
    "Asha Rao",
    "asha.rao@example.com | +91 98200 11111 | Bengaluru",
    "Summary: Machine learning engineer with 6 years of experience building NLP systems.",
    "Experience",
    "Senior ML Engineer, Example Analytics (2021 - 2025)",
    "Trained PyTorch models for resume matching and served them on GPU instances in AWS.",
    "ML Engineer, Sample Labs (2019 - 2021)",
    "Built data pipelines in Python and SQL; designed the reporting schema in PostgreSQL.",
    "Education: B.Tech in Computer Science, 2019",
    "Skills: Python, PyTorch, SQL, AWS, Docker",
]

# Only an image would be on a scanned CV: no text layer at all.
SCANNED_CV = []
