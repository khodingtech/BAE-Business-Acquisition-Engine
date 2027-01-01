from io import BytesIO
import importlib.metadata
from decimal import Decimal
import pytest
from pypdf import PdfReader
from reports import studio
from reports.pdf import render


def test_runtime_excludes_image_packages():
    for package in ("Pillow", "reportlab"):
        with pytest.raises(importlib.metadata.PackageNotFoundError):
            importlib.metadata.version(package)


@pytest.mark.parametrize(
    "kind",
    sorted(
        set(studio.sections)
        | {"Quotation", "Proposal", "Invoice", "Management report", "Sales call script"}
    ),
)
def test_pages_are_inert_and_complete(kind):
    attack = ") Tj ET /OpenAction ( <img src='file:///secret'>"
    x = dict(
        kind=kind,
        brand=studio.Brand(name="Synthetic Agency", footer="Test only").model_dump(),
        created="2027-01-01",
        number="DOC-0001",
        state="DRAFT",
        customer="Synthetic (R&D)",
        content=dict(
            expiry="2027-02-01",
            body="## Scope\n"
            + attack
            + "\n"
            + "Test body · Acornhoek & Résumé\n" * 125,
            months=6,
        ),
        totals=studio.totals(
            [studio.Line(label="Work", unit=Decimal("123.45"), quantity=2)], 6, 0
        ),
    )
    pdf = PdfReader(BytesIO(studio.export(x, "pdf")), strict=True)
    assert len(pdf.pages) >= 3
    assert "/OpenAction" not in pdf.trailer["/Root"]
    for page in pdf.pages:
        assert "/Annots" not in page and "DOC-0001" in page.extract_text()
        assert float(page.mediabox.height) == 842
    text = "\n".join(page.extract_text() for page in pdf.pages)
    assert attack in text and text.count("Résumé") == 125 and "Test only" in text
    if kind == "Proposal":
        assert "Business proposal" in pdf.pages[0].extract_text()
        assert "Scope" not in pdf.pages[0].extract_text()
    if kind == "Quotation":
        assert "R 246.90" in text and "Total payable over term" in text


def test_legacy_escaped_price():
    data = render(
        dict(
            kind="Proposal",
            agency="Test",
            id=2,
            created="2027-01-01",
            name="Test",
            body="(literal) <img> & test",
            cents=123456,
        )
    )
    text = PdfReader(BytesIO(data), strict=True).pages[0].extract_text()
    assert "1,234.56" in text and "(literal) <img> & test" in text
