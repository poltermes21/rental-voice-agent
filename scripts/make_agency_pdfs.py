"""Render data/agency_docs/*.md into PDFs (test material standing in for real agency documents)."""
from pathlib import Path

from fpdf import FPDF

DOCS_DIR = Path(__file__).resolve().parent.parent / "data" / "agency_docs"
AGENCY = "Urban Nest Barcelona"


def latin1(text: str) -> str:
    return text.encode("latin-1", "replace").decode("latin-1")


class AgencyPDF(FPDF):
    def header(self) -> None:
        self.set_y(10)
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 5, f"{AGENCY} | Tenant information", align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_y(self.t_margin)

    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", "", 8)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")


def render(md_path: Path) -> Path:
    pdf = AgencyPDF(format="A4")
    pdf.set_margins(20, 25, 20)
    pdf.set_auto_page_break(True, margin=22)
    pdf.add_page()
    pdf.set_title(latin1(md_path.read_text(encoding="utf-8").splitlines()[0].lstrip("# ")))
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        if line.startswith("# "):
            pdf.set_font("Helvetica", "B", 18)
            pdf.multi_cell(0, 9, latin1(line[2:]), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)
        elif line.startswith("## "):
            pdf.ln(3)
            pdf.set_font("Helvetica", "B", 13)
            pdf.multi_cell(0, 7, latin1(line[3:]), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
        else:
            pdf.set_font("Helvetica", "", 10.5)
            pdf.multi_cell(0, 5.5, latin1(line), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1.5)
    out = md_path.with_suffix(".pdf")
    pdf.output(str(out))
    return out


if __name__ == "__main__":
    for md in sorted(DOCS_DIR.glob("*.md")):
        print("wrote", render(md).name)
