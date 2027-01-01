"""Opt-in publication review queue. Never update national editions."""

import time
from pathlib import Path

from .geo_store import Cache, GeoError, safe_url
from .hospital_engine import PERIOD
from .hospital_extract import extract_file
from .hospital_inputs import fingerprint
from .hospital_patterns import audit, digest, identity
from .hospital_state import append, history
from .hospital_templates import VERIFIED
from .recovery import acquire


def review(folder, entry, offline=True, due=False, check=lambda: None, options=None):
    """Watch explicit, reviewed publication locations only. No arbitrary URL probing."""
    name = entry["name"]
    iso = entry["iso"]
    period = PERIOD[entry.get("interval", "monthly")]
    urls = entry["urls"]
    if not name or not isinstance(urls, list) or not 1 <= len(urls) <= 6:
        raise ValueError("Invalid publication list")
    for url in urls:
        safe_url(url)
        identity(url)
    path = Path(folder) / "publications"
    path.mkdir(mode=0o700, exist_ok=True, parents=True)
    if path.is_symlink():
        raise ValueError("Linked publication store")
    from .document_provider import capabilities
    from .document_worker import WEIGHTS
    from .ocr_automation import environment

    plan = digest(
        [entry, options, VERIFIED, WEIGHTS, environment(), capabilities(), "adaptive-2"]
    )
    with acquire(path):
        prior = next(history(path, "review", name), (None, {}))[1]
        if prior and prior["iso"] != iso:
            raise ValueError("Publication ID changed country")
        last = next(history(path, "health", name), (None, {}))[1]
        if (
            due
            and last.get("plan") == plan
            and last.get("online_success", 0) + period * 86400 > time.time()
        ):
            return {"state": "not due"}
        cache = Cache(path / "downloads", offline=offline, refresh=not offline)
        errors = []
        for url in urls:
            check()
            fmt = "pdf" if url.lower().endswith(".pdf") else "csv"
            kind = "health_pdf" if fmt == "pdf" else "health_csv"
            try:
                with cache.fetch(url, kind, check) as (src, info):
                    sha = fingerprint(src, check)
                    if sha != info["sha256"]:
                        raise ValueError("Fingerprint mismatch")
                    if (
                        prior.get("sha") == sha
                        and prior.get("url") == url
                        and prior.get("plan") == plan
                        and not prior.get("degraded")
                    ):
                        state = "unchanged"
                    else:
                        events = []
                        rows = list(
                            extract_file(
                                src,
                                kind=fmt,
                                iso3=iso,
                                source=url,
                                ocr="adaptive",
                                cache_dir=path / "cache",
                                check=check,
                                adaptive_options=options,
                                diagnostic=events.append,
                            )
                        )
                        check()
                        if not rows:
                            raise ValueError("No hospital evidence")
                        audit(
                            rows,
                            prior=prior.get("rows", ()),
                            regions=entry.get("regions", ()),
                        )
                        if any(
                            e["event"]
                            in ("fallback", "model_unavailable", "script_fallback")
                            for e in events
                        ):
                            errors.append(
                                {
                                    "url": url,
                                    "reason": "degraded extraction, check again",
                                }
                            )
                        if prior and prior["url"] != url:
                            for r in rows:
                                r["issues"].append(
                                    "alternate URL: check edition and coverage"
                                )
                        state = "review required"
                        append(
                            path,
                            "review",
                            name,
                            {
                                "url": url,
                                "iso": iso,
                                "plan": plan,
                                "sha": sha,
                                "rows": rows,
                                "events": events,
                                "degraded": bool(errors),
                                "prior_sha": prior.get("sha"),
                            },
                        )
                    result = {
                        "plan": plan,
                        "state": state,
                        "etag": info.get("etag"),
                        "modified": info.get("modified"),
                        "url": url,
                        "sha": sha,
                        "online_success": time.time()
                        if not offline and not errors
                        else 0,
                        "cache": info.get("cache"),
                        "errors": errors,
                        "changed_source": bool(prior and prior["url"] != url),
                    }
                    append(path, "health", name, result)
                    return result
            except (GeoError, OSError, ValueError) as exc:
                check()
                errors.append({"url": url, "reason": str(exc)[:200]})
        result = {"state": "failed", "errors": errors, "retained": prior.get("sha")}
        append(path, "health", name, result)
        return result
