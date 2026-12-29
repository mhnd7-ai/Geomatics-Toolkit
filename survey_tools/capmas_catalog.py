"""Bounded discovery on CAPMAS' official publication API, never a count source."""
import json
from urllib.parse import quote

from .geo_store import MB, Throttled, filehash
from .publisher_routes import CAPMAS

SEARCH = CAPMAS + "/api/Publication/Search?keyWord=" + quote("تعداد السكان") + "&PageSize=50&CurrentPage="
DETAIL = CAPMAS + "/api/Publication/"
TITLE = "النتائج النهائية لتعداد السكان"


def year_of(row):
    year = row["publicationDetail"]["year"]
    if type(year) is not int or not 1800 <= year <= 9999:
        raise ValueError("Invalid CAPMAS study year")
    return year


def catalogue(folder, transfer, check, failure_info):
    receipts = []

    def read(url):
        check()
        path = folder / f"page-{len(receipts)}"
        transfer(url, path, check, lambda *_: check(), limit=2*MB, retries=1)
        receipts.append(dict(url=url, sha256=filehash(path, check)))
        return json.loads(path.read_bytes())

    try:
        seen = set()
        matches = []
        page = 1
        while True:
            data = read(SEARCH + str(page))
            meta, rows = data["page"], data["data"]
            if page == 1:
                pages, total = meta["totalPages"], meta["totalCount"]
                if type(pages) is not int or not 1 <= pages <= 10 or type(total) is not int:
                    raise ValueError("Unbounded CAPMAS response")
            if (meta["currentPage"] != page or meta["totalPages"] != pages or
                    meta["totalCount"] != total or not isinstance(rows, list) or not 1 <= len(rows) <= 50):
                raise ValueError("Incomplete CAPMAS listing")
            for row in rows:
                ident = row["publicationDetail"]["id"]
                if type(ident) is not int or ident in seen:
                    raise ValueError("Repeated CAPMAS record")
                seen.add(ident)
                if TITLE in row["name"]:
                    publication = row["id"]
                    if type(publication) is not int or not 0 < publication < 10**9:
                        raise ValueError("Invalid publication identifier")
                    matches.append((year_of(row), publication))
            if page == pages:
                break
            page += 1
        if len(seen) != total or not matches:
            raise ValueError("No complete CAPMAS census listing")
        latest, publication = max(matches)
        return dict(latest=latest, observed=latest, catalog=SEARCH+"1", pages=receipts,
                    detail=DETAIL+str(publication), status="publisher search results")
    except Throttled:
        raise
    except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        # A detail record can corroborate a vintage but cannot prove recency.
        primary = failure_info(exc)
        try:
            row = read(DETAIL+"151")["data"]
        except Throttled:
            raise
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as secondary:
            return dict(latest=None, observed=None, catalog=SEARCH+"1", pages=receipts,
                        alternative_failure=failure_info(secondary), **primary)
        if row["id"] != 151 or TITLE not in row["name"]:
            raise ValueError("Unexpected CAPMAS publication")
        return dict(latest=None, observed=year_of(row), catalog=DETAIL+"151",
                    pages=receipts, primary_failure=primary, status="alternative detail only")
