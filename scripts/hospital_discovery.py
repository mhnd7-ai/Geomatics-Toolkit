"""Bounded publisher-index discovery. Never follow arbitrary links or promote counts."""

import concurrent.futures
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = Path(__file__).resolve().parents[1] / "docs/phase4"
TERMS = re.compile(
    r"hospital|hospitais|ospedal|hôpital|hôpitaux|hopitaux|health|santé|salud|saúde|saude|sanit|kranken|sykehus|sjukhus|sygehus|مستشف|صحة|بیمارستان|হাসপাতাল|โรงพยาบาล|病院|医院|병원|больнич|болниц|больниц|hastane|अस्पताल|sakit|bệnh viện|afya|эмнэлэг",
    re.IGNORECASE,
)
INDEX = re.compile(
    r"catalog|sitemap|archive|annual|yearbook|annuair|anuario|publica|statist|api/|open.data|données|التقرير|إصدارات|منشورات|آمار|年鉴|統計|statistik|통계",
    re.IGNORECASE,
)


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.href = None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.parts = []

    def handle_data(self, data):
        if self.href:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, " ".join(self.parts)))
            self.href = None


def discover(url, body):
    parser = Page()
    parser.feed(body)
    links = parser.links
    if body.lstrip().startswith(("{", "[")):
        stack = [json.loads(body)]
        while stack:
            obj = stack.pop()
            if isinstance(obj, list):
                stack.extend(obj)
            elif isinstance(obj, dict):
                stack.extend(obj.values())
                for k in ("url", "href", "download_url", "resource_url"):
                    if isinstance(obj.get(k), str):
                        links.append(
                            (obj[k], str(obj.get("title", obj.get("name", ""))))
                        )
    links.extend((s, "") for s in re.findall(r"<loc>\s*([^<]+)</loc>", body))
    found = {}
    for href, title in links:
        try:
            target = urljoin(url, href.strip())
            u = urlsplit(target)
            if (
                u.scheme != "https"
                or u.netloc != urlsplit(url).netloc
                or u.username
                or u.fragment
                or len(target) > 450
                or re.search(
                    "token|password|signature|session|key=", target, re.IGNORECASE
                )
            ):
                continue
        except ValueError:
            continue
        label = " ".join(title.split())[:120]
        subject = label + " " + u.path
        score = 2 * bool(TERMS.search(subject)) + bool(INDEX.search(subject))
        if score:
            found[target] = (score, label)
    return sorted(found, key=lambda x: (-found[x][0], x))[:12]


class Stop(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def probe(url):
    result = {"url": url, "utc": datetime.now(timezone.utc).isoformat()}
    try:
        with build_opener(Stop).open(
            Request(
                url,
                headers={
                    "User-Agent": "Geomatics-Toolkit/1.10.1 hospital-index research"
                },
            ),
            timeout=7,
        ) as r:
            data = r.read(2_000_001)
            result["http"] = r.status
            if len(data) > 2_000_000:
                return dict(result, error="size limit")
            result["sha256"] = hashlib.sha256(data).hexdigest()
            result["links"] = discover(
                url,
                data.decode(
                    r.headers.get_content_charset() or "utf8", errors="replace"
                ),
            )
    except HTTPError as e:
        result["http"] = e.code
    except (OSError, ValueError, LookupError, RecursionError) as e:
        result["error"] = type(e).__name__
    return result


def scan(row):
    url = row["office"].replace("http://", "https://", 1)
    if not url.startswith("https://") or urlsplit(url).hostname in {
        "www.spc.int",
        "www.oicstatcom.org",
        "www.tlcafrica.com",
        "oicnso.sesric.org",
        "www.undp.org",
        "dprk.un.org",
    }:
        return []
    results = [probe(url)]
    if results[0].get("http") == 200 and not results[0].get("error"):
        time.sleep(1)
        results.append(probe(urljoin(url, "/sitemap.xml")))
    return results


if __name__ == "__main__":
    rows = json.loads(
        (BASE / "hospitalA/matrix/hospital_matrix.json").read_text(encoding="utf8")
    )
    with (
        open(sys.argv[1], "x", encoding="utf8") as f,
        concurrent.futures.ThreadPoolExecutor(6) as pool,
    ):
        for row, data in zip(rows, pool.map(scan, rows)):
            print(
                json.dumps([row["iso3"], data], ensure_ascii=False), file=f, flush=True
            )
