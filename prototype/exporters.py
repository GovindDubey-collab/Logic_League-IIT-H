from __future__ import annotations

import io
import textwrap


def docx_export_available() -> bool:
    try:
        import docx  # noqa: F401

        return True
    except Exception:
        return False


def pdf_export_available() -> bool:
    try:
        from reportlab.pdfgen import canvas  # noqa: F401

        return True
    except Exception:
        return False


def markdown_to_docx_bytes(markdown_text: str) -> bytes:
    import docx

    document = docx.Document()
    for raw in markdown_text.splitlines():
        line = raw.strip()
        if not line:
            document.add_paragraph("")
            continue

        if line.startswith("# "):
            document.add_heading(line[2:].strip(), level=1)
        elif line.startswith("## "):
            document.add_heading(line[3:].strip(), level=2)
        elif line.startswith("### "):
            document.add_heading(line[4:].strip(), level=3)
        elif line.startswith("- "):
            document.add_paragraph(line[2:].strip(), style="List Bullet")
        elif line[:2].isdigit() and line[2:4] == ". ":
            document.add_paragraph(line[4:].strip(), style="List Number")
        else:
            document.add_paragraph(line)

    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def markdown_to_pdf_bytes(markdown_text: str) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    output = io.BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    width, height = A4
    x = 40
    y = height - 40
    line_height = 14

    for raw in markdown_text.splitlines():
        line = raw.strip()
        if not line:
            y -= line_height
            if y < 40:
                pdf.showPage()
                y = height - 40
            continue

        text = line
        if line.startswith("# "):
            pdf.setFont("Helvetica-Bold", 14)
            text = line[2:].strip()
        elif line.startswith("## "):
            pdf.setFont("Helvetica-Bold", 12)
            text = line[3:].strip()
        elif line.startswith("### "):
            pdf.setFont("Helvetica-Bold", 11)
            text = line[4:].strip()
        else:
            pdf.setFont("Helvetica", 10)
            if line.startswith("- "):
                text = f"* {line[2:].strip()}"

        wrapped = textwrap.wrap(text, width=105) or [""]
        for chunk in wrapped:
            pdf.drawString(x, y, chunk)
            y -= line_height
            if y < 40:
                pdf.showPage()
                y = height - 40

    pdf.save()
    return output.getvalue()

