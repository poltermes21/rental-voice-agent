import pytest
from fpdf import FPDF

from rental_agent.ingestion.pdf_loader import load_pdf


class Pdf(FPDF):
    def header(self) -> None:
        self.set_y(10)
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 5, "Acme Agency | Tenant information", align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_y(self.t_margin)

    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", "", 8)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")


def build(path, items):
    """items: list of (kind, text) with kind in title, h, p, page."""
    pdf = Pdf(format="A4")
    pdf.set_margins(20, 25, 20)
    pdf.set_auto_page_break(True, margin=22)
    pdf.add_page()
    for kind, text in items:
        if kind == "page":
            pdf.add_page()
            continue
        font = {"title": ("B", 18, 9), "h": ("B", 13, 7), "p": ("", 10.5, 5.5)}[kind]
        pdf.set_font("Helvetica", font[0], font[1])
        pdf.multi_cell(0, font[2], text, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)
    pdf.output(str(path))
    return path


def test_title_sections_and_body(tmp_path):
    path = build(tmp_path / "doc.pdf", [
        ("title", "Fees and Costs"),
        ("h", "Who pays"),
        ("p", "The landlord pays the agency fees."),
        ("h", "What is free"),
        ("p", "Viewings are free of charge."),
    ])
    doc = load_pdf(path)
    assert doc.title == "Fees and Costs"
    assert [h for h, _ in doc.sections] == ["Who pays", "What is free"]
    assert doc.sections[0][1] == "The landlord pays the agency fees."


def test_running_header_and_page_number_are_removed(tmp_path):
    path = build(tmp_path / "doc.pdf", [("title", "T"), ("h", "A"), ("p", "Body text here.")])
    text = " ".join(t for _, t in load_pdf(path).sections)
    assert "Acme Agency" not in text
    assert "Page 1" not in text


def test_wrapped_lines_are_joined_and_hyphenated_words_repaired(tmp_path):
    long = "The tenant must provide the documentation requested by the agency during the application " * 3
    path = build(tmp_path / "doc.pdf", [("title", "T"), ("h", "A"), ("p", long.strip())])
    body = load_pdf(path).sections[0][1]
    assert "\n" not in body
    assert body.startswith("The tenant must provide")


def test_bullets_keep_their_own_line(tmp_path):
    path = build(tmp_path / "doc.pdf", [
        ("title", "T"), ("h", "A"), ("p", "Costs:\n- First rent.\n- Deposit.\n- Utilities."),
    ])
    body = load_pdf(path).sections[0][1]
    assert body.splitlines() == ["Costs:", "- First rent.", "- Deposit.", "- Utilities."]


def test_paragraph_split_across_pages_is_merged(tmp_path):
    path = build(tmp_path / "doc.pdf", [
        ("title", "T"), ("h", "A"), ("p", "The deposit is returned within"),
        ("page", ""), ("p", "one month after the keys are handed back."),
    ])
    body = load_pdf(path).sections[0][1]
    assert body == "The deposit is returned within one month after the keys are handed back."


def test_document_without_headings_is_a_single_untitled_section(tmp_path):
    path = build(tmp_path / "plain_notes.pdf", [("p", "Just a paragraph."), ("p", "And another one.")])
    doc = load_pdf(path)
    assert doc.title == "Plain Notes"
    assert doc.sections == [(None, "Just a paragraph.\n\nAnd another one.")]


def test_pdf_without_text_is_rejected(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.output(str(tmp_path / "blank.pdf"))
    with pytest.raises(ValueError, match="no extractable text"):
        load_pdf(tmp_path / "blank.pdf")


def build_pages(path, pages, header_y):
    """One page per entry: a line at header_y (mm) and a body line in the middle of the page."""
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(False)
    pdf.set_font("Helvetica", "", 10.5)
    for header, body in pages:
        pdf.add_page()
        pdf.set_xy(20, header_y)
        pdf.cell(0, 5, header)
        pdf.set_xy(20, 140)
        pdf.cell(0, 5, body)
    pdf.output(str(path))
    return path


def test_repeated_header_just_outside_the_margin_is_removed(tmp_path):
    pages = [(f"Acme internal manual {i}", f"Body of page {'abc'[i]}.") for i in range(3)]
    path = build_pages(tmp_path / "doc.pdf", pages, header_y=30)  # ~10% from the top
    text = " ".join(t for _, t in load_pdf(path).sections)
    assert "internal manual" not in text
    assert "Body of page a." in text


def test_repeated_lines_in_the_middle_of_the_page_are_kept(tmp_path):
    pages = [("Intro line.", f"Annex {i}") for i in range(1, 4)]
    path = build_pages(tmp_path / "doc.pdf", pages, header_y=100)
    text = " ".join(t for _, t in load_pdf(path).sections)
    assert all(f"Annex {i}" in text for i in range(1, 4))
