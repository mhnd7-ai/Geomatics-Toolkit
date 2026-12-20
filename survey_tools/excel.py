"""Streaming OOXML writer. User text only ever appears in inline strings."""

from contextlib import contextmanager
from math import isfinite
import re
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P = "http://schemas.openxmlformats.org/package/2006/relationships"
STYLES = f"""<styleSheet xmlns="{S}">
<numFmts count="1"><numFmt numFmtId="164" formatCode="0.0##############"/></numFmts>
<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><color rgb="FFFFFFFF"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF126962"/></patternFill></fill></fills>
<borders count="1"><border/></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFill="1" applyFont="1"/><xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
<dxfs count="1"><dxf><font><color rgb="FFAD3030"/></font></dxf></dxfs></styleSheet>"""


def col(i):
    s = ""
    while i:
        i, n = divmod(i - 1, 26)
        s = chr(65 + n) + s
    return s


def cell(v, header=False):
    if v is None:
        return "<c/>"
    if type(v) in (int, float):
        if not isfinite(v):
            raise ValueError("Invalid spreadsheet number")
        if type(v) is float or abs(v) < 10**15:
            return f'<c s="{2 if type(v) is float else 0}"><v>{v}</v></c>'
    s = str(v)
    if (
        len(s.encode("utf-16-le")) > 65534
        or s.count("\n") > 253
        or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", s)
    ):
        raise ValueError("Text outside Excel limits")
    return f'<c t="inlineStr" s="{int(header)}"><is><t xml:space="preserve">{escape(s)}</t></is></c>'


@contextmanager
def workbook(
    path, headers, metadata=None, rtl=False, limit=1048576, *, sheet="Results"
):
    if not 1 <= len(headers) <= 16384 or not 2 <= limit <= 1048576:
        raise ValueError("Worksheet limits")
    with ZipFile(path, "x", compression=ZIP_DEFLATED) as book:
        names = []
        stream = None

        base = ""
        part = 0
        current = []

        def start(name, fields):
            nonlocal stream, count, last
            if (
                not 1 <= len(fields) <= 16384
                or not re.fullmatch(r"[\w -]{1,31}", name)
                or name.casefold() in {n.casefold() for n in names}
            ):
                raise ValueError("Invalid or duplicate worksheet")
            names.append(name)
            widths = "".join(
                f'<col min="{i}" max="{i}" width="{max(16, min(64, len(str(h)) * 1.5 + 8), 32 if str(h).lower() in ("original", "proposed", "description", "value", "error", "reason", "point_number", "id") else 20)}" customWidth="1"/>'
                for i, h in enumerate(fields, 1)
            )
            last = col(len(fields))
            stream = book.open(
                f"xl/worksheets/sheet{len(names)}.xml", "w", force_zip64=True
            )
            stream.write(
                f'<worksheet xmlns="{S}"><sheetViews><sheetView workbookViewId="0" rightToLeft="{int(rtl)}"><pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews><cols>{widths}</cols><sheetData>'.encode()
            )
            count = 0
            row(fields)

        def end():
            stream.write(
                f'</sheetData><autoFilter ref="A1:{last}{count}"/><conditionalFormatting sqref="A2:{last}{max(count, 2)}"><cfRule type="cellIs" dxfId="0" priority="1" operator="equal"><formula>"Error"</formula></cfRule></conditionalFormatting></worksheet>'.encode()
            )
            stream.close()

        def row(values):
            nonlocal count, part
            if len(values) != len(current):
                raise ValueError("Worksheet row width")
            if count == limit:
                end()
                part += 1
                suffix = f" {part}"
                start(base[: 31 - len(suffix)] + suffix, current)
            stream.write(
                (
                    "<row>" + "".join(cell(v, count == 0) for v in values) + "</row>"
                ).encode()
            )
            count += 1

        count = 0
        last = ""
        try:

            def switch(name, fields):
                nonlocal base, current, part
                if stream:
                    end()
                base, current, part = name, fields, 1
                start(name, fields)

            row.sheet = switch
            switch("Summary", ["Item", "Value"])
            for k, v in (metadata or {}).items():
                row([k, v])
            switch(sheet, headers)
            yield row
            end()
        finally:
            if stream:
                stream.close()
        sheets = rels = types = ""
        for i, name in enumerate(names, 1):
            sheets += f'<sheet name="{name}" sheetId="{i}" r:id="r{i}"/>'
            rels += f'<Relationship Id="r{i}" Type="{R}/worksheet" Target="worksheets/sheet{i}.xml"/>'
            types += f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        book.writestr("xl/styles.xml", STYLES)
        book.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{S}" xmlns:r="{R}"><sheets>{sheets}</sheets></workbook>',
        )
        book.writestr(
            "_rels/.rels",
            f'<Relationships xmlns="{P}"><Relationship Id="r1" Type="{R}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        )
        book.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="{P}">{rels}<Relationship Id="styles" Type="{R}/styles" Target="styles.xml"/></Relationships>',
        )
        book.writestr(
            "[Content_Types].xml",
            f'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>{types}</Types>',
        )
