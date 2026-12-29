"""Bounded, publisher-specific link discovery for byte-pinned releases."""
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import quote, urljoin, urlsplit

CAPMAS = "https://www.capmas.gov.eg:8080"
EG_INDEX = CAPMAS+"/api/Publication/Search?keyWord="+quote("مصر في أرقام")+"&PageSize=50&CurrentPage=1"
SC_INDEX = "https://www.scotlandscensus.gov.uk/documents/scotlands-census-2022-rounded-population-estimates-data/"
NI_INDEX = "https://www.nisra.gov.uk/publications/census-2021-person-and-household-estimates-data-zones-northern-ireland"
US_INDEX = "https://www2.census.gov/programs-surveys/decennial/2020/data/apportionment/"
UN_INDEX = "https://unstats.un.org/unsd/demographic-social/products/dyb/dyb_2025/"
BR_INDEX = "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2022/Brasil/BR/"
PAGES = (SC_INDEX,NI_INDEX,US_INDEX,UN_INDEX,BR_INDEX)
BR_SERIES = "https://apisidra.ibge.gov.br/values/t/4714/n3/all/v/93/p/"
POLICIES = {
    "aecf49bb0dfc603fabe347bfbad160c093380978fa985bf432ed57f958e0c90f":
        (EG_INDEX,r"/Publication/Pdf/[a-fA-F0-9-]{36}\.pdf"),
    "40dd2b48e67c0cd736ec776c7fc8d8fa231e4b9f39413dec110f9d4ec9b6561f":
        (SC_INDEX,r"/media/[\w/-]+/scotland-s-census-2022-first-results-rounded-population-estimates-data\.xlsx"),
    "75256392409cb30e7b7dc0a2929e17bc1174edf5b7ee97829d2b72079aeeb2bf":
        (NI_INDEX,r"/system/files/[\w/-]+/census-2021-ms-a01\.xlsx"),
    "70346bd7bb2019b48e7da57dcfc9ebdcbfcafdbec7650a5dd1d9638b1968a9e9":
        (US_INDEX,r"/programs-surveys/decennial/2020/[\w/-]+/apportionment-2020-table02\.xlsx"),
    "cd1e89b017650932cc80c98e15310b0ffd04ac879c8a28bc195ff1f6c898445d":
        (UN_INDEX,r"/unsd/demographic-social/products/dyb/[\w/-]+/DYB2025/table03\.xls"),
    "282ec7f0f0beeeead45e6609f4ffffce161bda04cb8ee0afcad2316d1c841bcb":
        (BR_INDEX,r"/organizacao_do_territorio/[\w/-]+/BR_UF_2022\.zip")
}


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self,tag,attrs):
        if tag=="a" and len(self.urls)<4096:
            self.urls.append(dict(attrs).get("href"))


def candidates(digest,page):
    index,pattern = POLICIES[digest]
    if index==EG_INDEX:
        links = [item["publicationDetail"]["pdfUrl"] for item in json.loads(page)["data"]
                 if item["id"]==167 and item["publicationDetail"]["year"]==2018]
    else:
        parser = Links()
        parser.feed(page.decode("utf-8-sig",errors="replace"))
        links = parser.urls
    found = []
    for href in links:
        if not isinstance(href,str) or len(href)>512 or any(c in href for c in "\r\n\\"):
            continue
        url = urljoin(index,href)
        parts = urlsplit(url)
        if (parts.scheme=="https" and parts.netloc==urlsplit(index).netloc
                and not parts.query and not parts.fragment and re.fullmatch(pattern,parts.path,re.ASCII|re.I)
                and url not in found):
            found.append(url)
            if len(found)==3:
                break
    return found


def alternatives(original,digest,folder,fetch,check):
    if digest=="3bffd8eef8d0ca97edf33d3d46b55a672a019ec9a3b287ec73ad6da61d037a0a":
        # SIDRA table 4714, state units, resident population, fixed census year.
        # Explicit formatting routes are eligible only under the same byte pin.
        return [url for url in (BR_SERIES+"2022/f/a", BR_SERIES+"2022/d/v93%200")
                if url != original]
    if digest not in POLICIES:
        return []
    index,_ = POLICIES[digest]
    with TemporaryDirectory(dir=folder) as tmp:
        page = Path(tmp)/"listing"
        fetch(index,page,check,lambda *_:check(),limit=2*1024**2,retries=1)
        return [url for url in candidates(digest,page.read_bytes()) if url!=original][:2]
