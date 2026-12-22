# Widget scenarios

[Records and timings](gui.json) use the extracted ZIP in QgsApplication, not 17 independent Desktop launches. Real providers were acquired separately. The downloader was denied in the GUI test, so none are live GUI retrieval. Six inhabited continents each have two or more cached real-data GUI paths. Cases A–P and R reached complete/summary.json. Some requested subchecks remain open as indicated.

Case | Coverage | Actual exercise and scope
---|---|---
A | Gauteng | Johannesburg PBF service sites, duplicate review and atlas. City extract inside larger boundary.
B | Kano | Regional roads and airport sample. No claim to test desert ecology.
C | Ar Riyad | Arabic search and NE reference layers. OSM services not verified here.
D | Tokyo | Japanese query and noncontiguous boundary. Remote islands make the mainland look small.
E | Lazio | gbOpen ADM2, preset round trip, NE roads and airports. Lower hierarchy tested separately.
F | Kriti | Island and reference transport sample.
G | Ontario | Broad coverage and area projection. No homonym corpus.
H | Distrito Federal | Historic identifier, Mexico City PBF. Outside the requested three Mexican samples.
I | São Paulo | Accented search and transport layers. Duplicate review exercised on separate PBF cases.
J | Metropolitan Santiago | Chilean local services. No DEM generated.
K | Queensland and New South Wales | Combined selection with separate coverage and two index rows.
L | Auckland | Island region, PBF and atlas.
M | Eastern, Fiji | Reference zero matches retained. Separate date-line checks.
N | Alexandria | HDX hierarchy and retained local service points. [Comparison](alexandria-regression.md).
O | Bayern and Salzburg | Two-country reference data. [O2](cross-border-validation.md) additionally used two providers.
P | Nairobi | Offline catalog and feature extraction. Network guard also covers all other cases.
Q | MOCK VERIFIED | Simulated 502, actual successful cache retry. Actual standalone public probe separately failed.
R | Delhi | Low memory PBF. Follow-up balanced run after immediate pause and cancellation returned the same 2538 rows. [Comparison](comparison.txt).
S | PARTIAL | New window restores previous São Paulo selection and runs. Changed versions rejected in unit tests. No forced crash and receipt recovery.
T | LOCAL FIXTURE VERIFIED | Qt mouse polygon draw, selection from project, prepare coverage. Choice dialog supplied programmatically.

Reproduce with qa/phase4b/gui.py NEW_FOLDER CACHE PBF_DIRECTORY A B C D E F G H I J K L M O P R and a separate N run using the HDX cache and Alexandria output root. replay.py CACHE NEW_FOLDER tests Q, S, T. Run from the extracted plugin's parent directory. [Additional results](replaylog.txt). Offline is default. No remote service probes in routine CI.

**Final packaged matrix** · The separate [90 UI paths](controls.json) exercised the last display optimization on all the named targets through the installed package modules in a QgsApplication host. The [first pass](before-redraw.json) includes two original cache lock failures and their successful retries. [Final counts](validation-checks.txt). On a separate native QGIS process [lifecycle.py](../../../qa/phase4b/lifecycle.py) opened and reopened the studio and tested active-job disposal and provider removal 20 times. [Process result](lifecycle.txt). These are 20 plugin lifetimes inside one process.
