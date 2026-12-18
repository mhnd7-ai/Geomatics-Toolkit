"""Static release checks. Actual hover and F1 dispatch require AutoCAD."""
import re
import unittest
from hashlib import sha256
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from autocad.build_marketplace import BUNDLE, CONTENTS, OUTPUT, ROOT, build

COMMANDS = {"GEOM" + k for k in "AREA COORD TABLE EXPORT NUMBER BEARING DEMO HELP".split()}
HELP = r"C:\Program Files\Autodesk\ApplicationPlugins\GeomaticsSurvey.bundle\Contents\Survey.chm"


def unpack(data):
    with ZipFile(BytesIO(data)) as z:
        return {p: z.read(p) for p in z.namelist()}


class Marketplace(unittest.TestCase):
    def setUp(self):
        self.zip = unpack(OUTPUT.read_bytes())
        self.manifest = ET.fromstring(self.zip[BUNDLE + "PackageContents.xml"])
        self.ui = unpack(self.zip[CONTENTS + "GeomaticsSurvey.cuix"])
        self.lisp = self.zip[CONTENTS + "geom-survey.lsp"].decode()

    def test_payload(self):
        built = unpack(build())
        for key in built:
            if key.endswith(".cuix"):
                self.assertEqual(unpack(built[key]), self.ui)
            else:
                self.assertEqual(built[key], self.zip[key])
        self.assertEqual(set(built), set(self.zip))
        for entry in self.manifest.iter("ComponentEntry"):
            self.assertIn(BUNDLE + entry.get("ModuleName").removeprefix("./"), self.zip)
        self.assertEqual(self.manifest.get("HelpFile"), "./Contents/Survey.chm")

    def test_project_artwork(self):
        self.assertEqual(self.manifest.get("Icon"), "./Contents/logo.png")
        for data, digest in [
            (self.zip[CONTENTS + "logo.png"], "5203f55f4abde1f54871acdf8d9700cd7e3bafd34834a88475e9633a66209eb4"),
            (self.ui["Survey16.ico"], "32911ba672e83aca5093feafa97ca2b3035386467bb1540ca8e7ea9dd0af026c"),
            (self.ui["Survey32.ico"], "55987cef283f3a56fe044f44313e08889fa4ead7fd7b58816bccdfd3374c1ec7"),
        ]:
            self.assertEqual(sha256(data).hexdigest(), digest)

    def test_command_help(self):
        self.assertCountEqual(re.findall(r"\(defun c:(GEOM\w+)", self.lisp), COMMANDS)
        names = self.lisp.split("(foreach name '(", 1)[1].split(")", 1)[0]
        self.assertCountEqual(re.findall(r'"(GEOM\w+)"', names), COMMANDS)
        self.assertIn('(setfunhelp (strcat "c:" name) path (strcase name T) "HH_DISPLAY_TOPIC")', self.lisp)
        chm = self.zip[CONTENTS + "Survey.chm"]
        self.assertEqual(sha256(chm).hexdigest(), "b5fa88d77d958fb0ad1bd7567609d3f2ec4e4984ae0ba719f4eefe35b8fb050e")
        entries = list(self.manifest.iter("Command"))
        self.assertCountEqual([e.get("Global") for e in entries], COMMANDS)
        for entry in entries:
            name = entry.get("Global")
            page = name.lower() + ".htm"
            self.assertEqual(entry.get("HelpTopic"), name.lower())
            self.assertIn(("/" + page).encode(), chm)
            self.assertIn(f"<h1>{name}</h1>", (ROOT / "help" / page).read_text(encoding="cp1252"))

    def test_hover_routes(self):
        buttons = list(ET.fromstring(self.ui["RibbonRoot.cui"]).iter("RibbonCommandButton"))
        macros = list(ET.fromstring(self.ui["MenuGroup.cui"]).iter("MenuMacro"))
        tips = ET.fromstring(self.zip[CONTENTS + "GeomaticsSurvey.xaml"])
        self.assertEqual((len(buttons), len(macros), len(tips)), (8, 8, 8))
        self.assertCountEqual([b.findtext("TooltipTitle") for b in buttons], COMMANDS)
        for button in buttons:
            name = button.findtext("TooltipTitle")
            with self.subTest(name=name):
                macro, = [m.find("Macro") for m in macros if m.get("UID") == button.get("MenuMacroID")]
                self.assertEqual(macro.findtext("Command"), "^C^C" + name + ";")
                self.assertEqual(macro.findtext("CLICommand"), name)
                self.assertEqual(macro.find("SmallImage").get("Name"), "Survey16.ico")
                self.assertEqual(macro.find("LargeImage").get("Name"), "Survey32.ico")
                tip = macro.find("ToolTip")
                link = tip.find("ExtendedContent")
                self.assertEqual(link.get("UriSource"), "GeomaticsSurvey.xaml")
                self.assertEqual(link.get("SourceKey"), button.get("UID"))
                xaml, = [t for t in tips if t.get("{http://schemas.microsoft.com/winfx/2006/xaml}Key") == button.get("UID")]
                self.assertEqual(xaml.get("IsHelpEnabled"), "True")
                self.assertEqual(xaml.get("Title"), name)
                for item in (tip, xaml):
                    self.assertEqual(item.get("HelpTopic"), name.lower())
                    self.assertEqual(item.get("HelpSource"), HELP)
