"""A4 output with built-in PDF fonts, literal text and filled rectangles only."""

from io import BytesIO
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject


def font(name):
    return DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject(name),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        }
    )


class Pages:
    def __init__(self):
        self.writer = PdfWriter()
        self.commands = []
        self.size = 10
        self.bold = False

    @property
    def number(self):
        return len(self.writer.pages) + 1

    def colour(self, value):
        r, g, b = bytes.fromhex(value.removeprefix("#"))
        self.commands.append(f"{r / 255:.5f} {g / 255:.5f} {b / 255:.5f} rg")

    def rect(self, x, y, width, height):
        self.commands.append(f"{x} {y} {width} {height} re f")

    def style(self, size, bold=False):
        self.size = size
        self.bold = bold

    def text(self, x, y, value):
        # Hex strings prevent PDF operators in customer input. Never parse markup or URLs.
        data = value.encode("cp1252", errors="backslashreplace")
        face = "F2" if self.bold else "F1"
        scale = min(100, int((553 - x) * 100 / max(1, self.size * len(data))))
        self.commands.append(
            f"BT /{face} {self.size} Tf {scale} Tz {x} {y} Td <{data.hex()}> Tj ET"
        )

    def advance(self):
        page = self.writer.add_blank_page(width=595, height=842)
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject(
                    {
                        NameObject("/F1"): font("/Helvetica"),
                        NameObject("/F2"): font("/Helvetica-Bold"),
                    }
                )
            }
        )
        stream = DecodedStreamObject()
        stream.set_data(("\n".join(self.commands) + "\n").encode("ascii"))
        page.replace_contents(stream.flate_encode())
        self.commands.clear()

    def finish(self):
        self.advance()
        output = BytesIO()
        self.writer.write(output)
        return output.getvalue()
