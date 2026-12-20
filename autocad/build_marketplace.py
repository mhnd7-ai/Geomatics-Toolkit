"""Build the AutoCAD 2027 review bundle using only Python's standard library."""
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import quoteattr
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "GeomaticsSurvey-2027-RC3.zip"
BUNDLE = "GeomaticsSurvey.bundle/"
CONTENTS = BUNDLE + "Contents/"


def archive(files):
    data = BytesIO()
    with ZipFile(data, "w") as dest:
        for name, content in sorted(files.items()):
            dest.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
    return data.getvalue()


def tooltips(menu):
    lines = ['<ResourceDictionary xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"',
             ' xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"',
             ' xmlns:ad="clr-namespace:Autodesk.Windows;assembly=AdWindows">']
    # The CUI is a checked-in UTF-8 build input, not arbitrary user XML.
    # Reject DTDs/entities before using the standard-library parser.
    xml = menu.decode("utf-8")
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
        raise ValueError("DTD and entity declarations are not supported")
    for macro in ET.fromstring(xml).iter("Macro"):  # nosec B314
        tip = macro.find("ToolTip")
        key = tip.find("ExtendedContent").attrib["SourceKey"]
        command = macro.findtext("CLICommand")
        lines.append(
            f'  <ad:RibbonToolTip x:Key={quoteattr(key)} Title={quoteattr(command)} '
            f'HelpSource={quoteattr(tip.attrib["HelpSource"])} '
            f'HelpTopic={quoteattr(tip.attrib["HelpTopic"])} IsHelpEnabled="True">'
            f'<ad:RibbonToolTip.ExpandedContent><TextBlock Text={quoteattr(macro.findtext("Name"))}/>'
            '</ad:RibbonToolTip.ExpandedContent></ad:RibbonToolTip>')
    return "\n".join(lines + ["</ResourceDictionary>"]).encode()


def build():
    ui = ROOT / "ui"
    parts = {name: (ui / name).read_bytes() for name in (
        "Header.cui", "MenuGroup.cui", "RibbonRoot.cui", "_rels/.rels",
        "[Content_Types].xml", "Menu_Package_Info.xml", "Survey16.ico", "Survey32.ico")}
    files = {
        "GeomaticsSurvey.cuix": archive(parts),
        "GeomaticsSurvey.xaml": tooltips(parts["MenuGroup.cui"]),
        "logo.png": (ROOT.parent / "docs/media/logo.png").read_bytes(),
        "LICENSE": (ROOT.parent / "LICENSE").read_bytes(),
        "PRIVACY.md": (ROOT / "PRIVACY.md").read_bytes(),
        "Survey.chm": (ROOT / "help/Survey.chm").read_bytes(),
        "Help.html": (ROOT / "help/Help.html").read_bytes(),
        "geom-survey.lsp": b"\n".join((ROOT / name).read_bytes()
                                      for name in ("geom-survey.lsp", "f1.lsp")),
    }
    payload = {CONTENTS + name: data for name, data in files.items()}
    payload[BUNDLE + "PackageContents.xml"] = (ROOT / "PackageContents.xml").read_bytes()
    return archive(payload)


if __name__ == "__main__":
    OUTPUT.write_bytes(build())
    print(OUTPUT)
