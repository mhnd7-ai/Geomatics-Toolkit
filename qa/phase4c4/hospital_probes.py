"""One bounded public metadata probe per route. No redirection or statistical promotion."""

import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

URLS = {
    "WHO GHO": "https://ghoapi.azureedge.net/api/Indicator",
    "WHO EMRO": "https://www.emro.who.int/entity/statistics/",
    "WHO AFRO / African Health Observatory": "https://files.aho.afro.who.int/afahobckpcontainer/production/files/Zimbabwe_Comprehensive_HLMA_Report_2023_2023_v5.pdf",
    "WHO SEARO": "https://www.who.int/southeastasia/health-topics/health-systems",
    "WHO Western Pacific": "https://www.who.int/westernpacific/health-topics/hospitals",
    "WHO Europe": "https://gateway.euro.who.int/en/indicators/hfa_471-5011-number-of-hospitals/",
    "PAHO": "https://www.paho.org/sites/default/files/InformationSystemsandInformationTechnologyinHealth.pdf",
    "Africa CDC": "https://africacdc.org/resources/",
    "World Bank": "https://api.worldbank.org/v2/indicator/SH.MED.BEDS.ZS?format=json",
    "OECD": "https://sdmx.oecd.org/public/rest/v1/data/OECD.ELS.HD,DSD_HEALTH_REAC_HOSP@DF_HOSP,1.1/.H.HSPTL.._T....?format=csvfile",
    "Eurostat": "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/hlth_rs_bds?lang=en&geo=DK",
    "ASEANstats": "https://data.aseanstats.org/",
    "GCC-Stat": "https://gccstat.org/en/",
    "UNData": "https://data.un.org/Search.aspx?q=hospitals",
    "UNICEF": "https://www.unicef.org/ethiopia/media/12556/file/UNICEF_Ethiopia_Health_Budget_Brief_2024",
    "DHS": "https://api.dhsprogram.com/rest/dhs/indicators?f=json&perpage=20&search=hospitals",
    "WHO SARA": "https://www.who.int/data/data-collection-tools/service-availability-and-readiness-assessment-(sara)",
    "Healthsites": "https://healthsites.io/api/docs/",
    "HDX CKAN": "https://data.humdata.org/api/3/action/package_search?q=hospital&rows=5",
    "DHIS2 public demo": "https://play.dhis2.org/stable-2-42-1/api/organisationUnits.json?pageSize=1",
}


class Direct(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def probe(url):
    with build_opener(Direct()).open(
        Request(
            url,
            headers={
                "User-Agent": "Geomatics-Toolkit/1.10.1 (hospital catalogue research)"
            },
        ),
        timeout=10,
    ) as response:
        block = response.read(3000001)
        if len(block) > 3000000:
            return response.status, "size limit", ""
        detail = response.headers.get_content_type()
        if url == URLS["WHO GHO"]:
            detail = " | ".join(
                r["IndicatorName"]
                for r in json.loads(block)["value"]
                if "hospital" in r["IndicatorName"].lower()
            )[:750]
        if url == URLS["HDX CKAN"]:
            detail = " | ".join(
                r["name"] for r in json.loads(block)["result"]["results"]
            )
        return response.status, detail, hashlib.sha256(block).hexdigest()


if __name__ == "__main__":
    with open(sys.argv[1], "x", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["name", "url", "utc", "http", "detail", "sha256"])
        for name, url in URLS.items():
            try:
                result = probe(url)
            except HTTPError as e:
                result = e.code, e.reason, ""
            except (URLError, OSError, KeyError, ValueError) as e:
                result = "", type(e).__name__, ""
            writer.writerow(
                [name, url, datetime.now(timezone.utc).isoformat(), *result]
            )
            f.flush()
