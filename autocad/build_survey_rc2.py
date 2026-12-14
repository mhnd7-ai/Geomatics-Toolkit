from pathlib import Path as P
import zipfile as z,xml.etree.ElementTree as E,shutil,re,html
from PIL import Image
base='https://github.com/mhnd7-ai/Geomatics-Toolkit'
url=base+'/blob/main/autocad/PRIVACY.md'
# Run from a clean staging directory with Pillow installed.
# python /path/to/autocad/build_survey_rc2.py
# First compile autocad/help/Survey.hhp with chmcmd.
src=P(__file__).resolve().parent
b=P('GeomaticsSurvey.bundle')
if b.exists(): raise FileExistsError('Use a clean staging directory')
for local,source in [('geom-survey.lsp',src/'geom-survey.lsp'), ('LICENSE',src.parent/'LICENSE'), ('logo.png',src.parent/'docs/media/logo.png'), ('PRIVACY.md',src/'PRIVACY.md'), ('Survey.chm',src/'help/Survey.chm'), ('f1.lsp',src/'f1.lsp')]:
 if P(local).exists(): raise FileExistsError(local)
 shutil.copy(source,local)
d=b/'Contents'
d.mkdir(exist_ok=True,parents=True)
for f in ['LICENSE','PRIVACY.md','logo.png']:shutil.copy(f,d/f)
commands=dict(AREA='Area and perimeter',COORD='Label XYZ',EXPORT='Export CSV',TABLE='Coordinate table',NUMBER='Number parcels',BEARING='Length and azimuth',DEMO='Practice drawing',HELP='Help and privacy')
help_path=r'C:\Program Files\Autodesk\ApplicationPlugins\GeomaticsSurvey.bundle\Contents\Survey.chm'
shutil.copy("Survey.chm",d/"Survey.chm")
s=P('geom-survey.lsp').read_text()+'''
(defun c:GEOMHELP (/ path)
  (if (setq path (gs:help-path)) (help path "geomhelp" "HH_DISPLAY_TOPIC"))
  (prompt "\\nGeomatics Toolkit Survey | Start with GEOMDEMO in an empty Model tab.")
  (prompt "\\nGEOMAREA GEOMCOORD GEOMEXPORT GEOMTABLE GEOMNUMBER GEOMBEARING")
  (prompt "\\nPrivacy: '''+url+'''")
  (princ))
'''
s+=P("f1.lsp").read_text()
(d/'geom-survey.lsp').write_text(s)
(d/'Help.html').write_text(f'''<!doctype html><meta charset="utf-8"><title>Geomatics Toolkit Survey</title>
<style>body{{max-width:44em;margin:3em auto;font:18px/1.6 system-ui;color:#153147}}a{{color:#065c71}}</style><h1>Geomatics Toolkit Survey</h1>
<p>1.0.0 · Mohanad Reda Ebead</p>
<p>Open the Model tab in a blank drawing. Run GEOMDEMO. Run GEOMAREA and select both rectangles. Expect 7200 square units and 460 perimeter units. For coordinates select the larger rectangle alone.</p>
<ul>'''+''.join(f'<li><b>GEOM{k}</b> — {v}</li>' for k,v in commands.items())+f'''</ul>
<p>Use simple closed lightweight polylines for areas. Overlaps count separately. Numbering uses bounding box centres for parcels. WCS coordinates, drawing units and horizontal lengths apply. Azimuth is clockwise from +Y. Arcs are skipped for azimuths. Labels are static. Choose a new CSV name to avoid overwriting existing data.</p>
<a href="{url}">Privacy policy</a> · <a href="{base}/issues">Support</a><pre style="white-space:pre-wrap">{html.escape(P('PRIVACY.md').read_text())}</pre>''')
cs=''.join(f'<Command Global="GEOM{k}" Local="GEOM{k}" HelpTopic="geom{k.lower()}"/>' for k in commands)
(b/'PackageContents.xml').write_text(f'''<?xml version="1.0" encoding="utf-8"?>
<ApplicationPackage SchemaVersion="1.0" AutodeskProduct="AutoCAD" ProductType="Application" Name="Geomatics Toolkit Survey" AppVersion="1.0.0" Description="Parcel measurements, annotations and coordinate exports" Author="Mohanad Reda Ebead" Icon="./Contents/logo.png" HelpFile="./Contents/Survey.chm" ProductCode="{{AFDC8A8B-0988-49B1-B434-CEC6045D2551}}" UpgradeCode="{{37AE5CF4-5F0A-430C-BA2B-AEAA0D858B18}}">
<CompanyDetails Name="Mohanad Reda Ebead" Url="{base}"/>
<Components>
<RuntimeRequirements OS="Win64" Platform="AutoCAD" SeriesMin="R26.0" SeriesMax="R26.0"/>
<ComponentEntry AppName="GeomaticsSurvey" ModuleName="./Contents/geom-survey.lsp" PerDocument="True" LoadOnCommandInvocation="True"><Commands GroupName="EBEAD_SURVEY">{cs}</Commands></ComponentEntry>
<ComponentEntry AppName="GeomaticsSurveyUI" ModuleName="./Contents/GeomaticsSurvey.cuix" LoadOnAutoCADStartup="True"/>
</Components></ApplicationPackage>''')
rev='<ModifiedRev MajorVersion="26" MinorVersion="0" UserVersion="1"/>'
parts={'Header.cui':f'<CustSection><FileVersion MajorVersion="0" MinorVersion="6" IncrementalVersion="1" UserVersion="1"/><Header><CommonConfiguration><CommonItems>{rev}</CommonItems></CommonConfiguration></Header></CustSection>'}
mac=btn=''
for k,v in commands.items():
 mac+=f'<MenuMacro UID="ME_{k}"><Macro type="Any"><Revision MajorVersion="16" MinorVersion="2" UserVersion="1"/>{rev}<Name xlate="true" UID="NM_{k}">{v}</Name><Command>^C^CGEOM{k};</Command><HelpString xlate="true" UID="HS_{k}">{v}</HelpString><SmallImage Name="Survey16.ico"/><LargeImage Name="Survey32.ico"/><CLICommand xlate="true" UID="CL_{k}">GEOM{k}</CLICommand><ToolTip HelpTopic="geom{k.lower()}" HelpSource="{help_path}"/></Macro></MenuMacro>'
 btn+=f'<RibbonCommandButton UID="BT_{k}" Id="AcRibbonCommandButton" Text="{v}" ButtonStyle="LargeWithText" MenuMacroID="ME_{k}"><TooltipTitle xlate="true" UID="TT_{k}">GEOM{k}</TooltipTitle>{rev}</RibbonCommandButton>'
parts['MenuGroup.cui']=f'<MenuGroup Name="EBEADSURVEY" DisplayName="Geomatics Survey"><MacroGroup Name="User">{mac}</MacroGroup></MenuGroup>'
parts['RibbonRoot.cui']=f'''<RibbonRoot><RibbonPanelSourceCollection><RibbonPanelSource UID="EB_PANEL" Text="Geomatics Survey" HiddenInEditor="false">{rev}<Name xlate="true" UID="EB_NAME">Geomatics Survey</Name><RibbonRow UID="EB_ROW">{rev}<RibbonSplitButton UID="EB_MENU" Id="AcRibbonSplitButton" Text="Survey" Behavior="DropDownFollow" ListStyle="IconText" ButtonStyle="LargeWithText" Grouping="false">{rev}{btn}</RibbonSplitButton></RibbonRow><RibbonPanelBreak UID="EB_BR" Id="AcRibbonPanelBreak">{rev}</RibbonPanelBreak></RibbonPanelSource></RibbonPanelSourceCollection><RibbonTabSourceCollection><RibbonTabSource Text="Plug-ins" UID="EB_TAB">{rev}<Name xlate="true" UID="EB_TNAME">Plug-ins</Name><Alias>ID_ADDINSTAB</Alias><RibbonPanelSourceReference UID="EB_REF" PanelId="EB_PANEL" ResizeStyle="Default">{rev}</RibbonPanelSourceReference></RibbonTabSource></RibbonTabSourceCollection></RibbonRoot>'''
import io
icons={}
for n in (16,32):
 buf=io.BytesIO()
 Image.open('logo.png').resize((n,n),Image.Resampling.LANCZOS).save(buf,'ICO',sizes=[(n,n)],bitmap_format='bmp')
 icons[f'Survey{n}.ico']=buf.getvalue()
names=list(parts)+list(icons)
parts['_rels/.rels']='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(f'<Relationship Type="{("Image" if p in icons else "CUI")}" Target="/{p}" Id="R{i}"/>' for i,p in enumerate(names))+'</Relationships>'
parts['Menu_Package_Info.xml']='<MenuPackageParts>'+''.join(f'<PartData PartData_Name="/{p}" PartData_Modified="2026-12-14T00:00:00.0000000+00:00"/>' for p in names+['Menu_Package_Info.xml'])+'</MenuPackageParts>'
parts['[Content_Types].xml']='<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="cui" ContentType="text/xml"/><Default Extension="xml" ContentType="text/xml"/><Default Extension="ico" ContentType="image/vnd.microsoft.icon"/><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/></Types>'
with z.ZipFile(d/'GeomaticsSurvey.cuix','w',8) as f:
 for p,v in parts.items():E.fromstring(v);f.writestr(p,'<?xml version="1.0" encoding="utf-8"?>'+v)
 for p,v in icons.items():f.writestr(p,v)
root=E.parse(b/'PackageContents.xml')
assert all((b/e.get('ModuleName')).exists() for e in root.iter('ComponentEntry'))
assert set(re.findall(r'\(defun c:(GEOM\w+)',s))==set(e.get('Global') for e in root.iter('Command'))==set(re.findall(r'\^C\^C(GEOM\w+);',mac))
assert z.ZipFile(d/'GeomaticsSurvey.cuix').testzip()==None
assert (d/'Survey.chm').read_bytes().startswith(b'ITSF')
assert set(x.get('HelpTopic') for x in root.iter('Command'))==set(x.get('HelpTopic') for x in E.fromstring(parts['MenuGroup.cui']).iter('ToolTip'))=={'geom'+k.lower() for k in commands}
assert len(list(E.fromstring(parts['RibbonRoot.cui']).iter('RibbonCommandButton')))==8
depth=0
for line in s.splitlines():
 line=re.sub(r'"[^"]*"','',line).split(';')[0]
 depth+=line.count('(')-line.count(')')
 assert depth>=0
assert depth==0
with z.ZipFile('GeomaticsSurvey-2027-RC2.zip' ,'w',8) as f:
 for p in b.rglob('*'):
  if p.is_file():f.write(p)
