"""Reviewed publication rows. Accept only the exact PDF edition, never a URL alone."""

from .geo_store import filehash

EDITIONS = {
    "Bhutan NSB": ("BTN",2024,"Statistical Yearbook 2025, table 2.1 (2024 column, includes upgraded hospitals). Facts summary has a different year.",
        "https://nsb.gov.bt/wp-content/uploads/2026/09/Statistical-Yearbook-2025.pdf", "0571c395dd5b3bb580de4d56c736b9e81a296623304496c1198eda1643a163cb", {"hospitals":59}),
    "Brunei DEPS": ("BRN",2024,"BDSYB 2024, table 15.1, excludes clinics",
        "https://www.deps.gov.bn/wp-content/uploads/2025/10/BDSYB_2024.pdf", "03d55be33c2bc2de14c4c019c5f699b794d75d99612fb32c2bde563a1c9538ce", {"hospitals":7,"public_hospitals":4,"private_hospitals":3}),
    "Ecuador INEC": (
        "ECU",
        2023,
        "ECEH sections 1 and 15, reporting facilities",
        "https://www.ecuadorencifras.gob.ec/documentos/web-inec/Estadisticas_Sociales/Camas_Egresos_Hospitalarios/2023/Boletin_tecnico_ECEH_2023.pdf",
        "58dc8128197c2fd04e3ee80b302d5cccd4922f022cb8cb3fc1cce03e61951f52",
        {
            "inpatient_facilities": 627,
            "available_public_beds": 14080,
            "available_private_beds": 9565,
        },
    ),
    "Mongolia HDC": (
        "MNG",
        2024,
        "Health Indicators sections 4.1 and 4.8",
        "https://hdc.gov.mn/media/files/health%20indicator-2024___2025-10-13%20edited%20by.pdf",
        "15ad7a6b8363e45a584b378413edc61f9b98b28aea29e4586a6455669bda8b26",
        {
            "private_hospitals": 229,
            "private_clinics": 1588,
            "inpatient_beds_used": 30117,
        },
    ),
    "Jordan DOS": (
        "JOR",
        2024,
        "Yearbook Table 14.11, Amman beds include rehabilitation centre in Balqa",
        "https://dosweb.dos.gov.jo/databank/yearbook/YearBook_2024.pdf",
        "374233909f4de1912eda8fdc49b4c413e9abdc9765e9f4fb91a6a67d6bd4684f",
        {
            "hospitals": 120,
            "hospital_beds": 16325,
            "private_hospitals": 70,
            "ministry_hospitals": 32,
            "other_government_hospitals": 18,
        },
    ),
    "NHC China": (
        "CHN",
        2024,
        "Table 1",
        "https://www.nhc.gov.cn/guihuaxxs/c100133/202512/f1c3a3c617484a27a1a26a468afbaeee/files/2024%E5%B9%B4%E6%88%91%E5%9B%BD%E5%8D%AB%E7%94%9F%E5%81%A5%E5%BA%B7%E4%BA%8B%E4%B8%9A%E5%8F%91%E5%B1%95%E7%BB%9F%E8%AE%A1%E5%85%AC%E6%8A%A5-20251201161542231.pdf",
        "af6c3ff0c3b8954fd2a75164f0340051ac41b4f4bcd5476e5dbf4dc55fab36f6",
        {
            "hospitals": 38710,
            "public_hospitals": 11754,
            "private_hospitals": 26956,
            "hospital_beds": 8119877,
            "community_health_centers": 10228,
        },
    ),
    "Kemenkes": (
        "IDN",
        2023,
        "Annex 8.a",
        "https://www.kemkes.go.id/app_asset/file_content_download/172231123666a86244b83fd8.51637104.pdf",
        "4147be8dff206d9d488509287717d912f64a974dd136b0789728a3302bdd1aed",
        {"hospitals": 3155, "general_hospitals": 2636, "specialized_hospitals": 519},
    ),
    "FCSC": (
        "ARE",
        2023,
        "Hospitals and Hospital Beds 2023",
        "https://fcsc.gov.ae/wp-content/uploads/2025/12/UAE-Unified-Numbers-En.pdf",
        "a688b6908a9bbeda49a68b6ac50d5d57f1daf9afc97628682f025ccff029c7ea",
        {
            "hospitals": 175,
            "private_hospitals": 119,
            "public_hospitals": 56,
            "hospital_beds": 18497,
            "clinics_and_health_centers": 5769,
        },
    ),
    "GASTAT": (
        "SAU",
        2024,
        "Healthcare Establishments p.1",
        "https://www.stats.gov.sa/documents/20117/2435273/Healthcare%2BEstablishments%2Band%2BWorkforce%2BStatistics%2BPublication%2B2024%2BEN%2B%281%29.pdf/a9775b6f-5333-c2d7-4f32-dcb5d8c549b0",
        "b173f8e82fccc8d26c53d929c06ea01bee737ab9a829751127f94d4c155207d3",
        {
            "hospitals": 516,
            "private_pharmacies": 10819,
            "doctors": 129772,
            "nurses": 243336,
            "midwives": 6139,
        },
    ),
    "DOSM": (
        "MYS",
        2024,
        "Government health services table",
        "https://www.dosm.gov.my/uploads/release-content/file_20260903105212.pdf",
        "da20e447d4ad5c54c7c1f62ef802028f395e31255641db2727761ab012306b85",
        {
            "public_hospitals": 163,
            "public_beds": 52919,
            "government_health_clinics": 1162,
        },
    ),
    "PBS": (
        "PAK",
        2024,
        "Table 4.1 Public sector, All Areas",
        "https://www.pbs.gov.pk/wp-content/uploads/2020/07/COMPENDIUM-GENDER-2026-Final-29.7.26.pdf",
        "2353bf209d1e73edf655532206849137ab11358ead71e0a7a7b306b25b14ffff",
        {"public_hospitals": 1934, "public_beds": 154218, "rural_health_centers": 802},
    ),
}

# General and specialized hospitals in published province order, Annex 8.a.
PROVINCES = {
    "Aceh": (69, 8),
    "Sumatera Utara": (186, 26),
    "Sumatera Barat": (52, 30),
    "Riau": (65, 14),
    "Jambi": (39, 3),
    "Sumatera Selatan": (69, 16),
    "Bengkulu": (23, 3),
    "Lampung": (62, 19),
    "Kepulauan Bangka Belitung": (23, 4),
    "Kepulauan Riau": (33, 5),
    "DKI Jakarta": (140, 56),
    "Jawa Barat": (355, 59),
    "Jawa Tengah": (299, 46),
    "DI Yogyakarta": (62, 18),
    "Jawa Timur": (340, 83),
    "Banten": (103, 25),
    "Bali": (63, 12),
    "Nusa Tenggara Barat": (38, 7),
    "Nusa Tenggara Timur": (56, 3),
    "Kalimantan Barat": (48, 8),
    "Kalimantan Tengah": (30, 3),
    "Kalimantan Selatan": (43, 9),
    "Kalimantan Timur": (47, 11),
    "Kalimantan Utara": (16, 0),
    "Sulawesi Utara": (49, 8),
    "Sulawesi Tengah": (36, 4),
    "Sulawesi Selatan": (97, 28),
    "Sulawesi Tenggara": (39, 4),
    "Gorontalo": (19, 1),
    "Sulawesi Barat": (13, 2),
    "Maluku": (29, 1),
    "Maluku Utara": (21, 2),
    "Papua": (18, 1),
    "Papua Barat": (12, 0),
    "Papua Selatan": (8, 0),
    "Papua Tengah": (13, 0),
    "Papua Pegunungan": (9, 0),
    "Papua Barat Daya": (12, 0),
}


# Table 14.11. Total beds, hospitals, other government, private, ministry.
JORDAN = {
    "Amman": (8834, 60, 10, 47, 3),
    "Balqa": (1071, 6, 0, 1, 5),
    "Zarqa": (1208, 9, 1, 6, 2),
    "Madaba": (191, 3, 0, 1, 2),
    "Irbid": (2459, 18, 2, 8, 8),
    "Mafraq": (579, 7, 1, 2, 4),
    "Jarash": (167, 2, 0, 1, 1),
    "Ajloun": (433, 2, 1, 0, 1),
    "Karak": (521, 5, 1, 2, 2),
    "Tafiela": (310, 2, 1, 0, 1),
    "Ma'an": (232, 2, 0, 0, 2),
    "Aqaba": (320, 4, 1, 2, 1),
}
COLUMNS = (
    "hospital_beds",
    "hospitals",
    "other_government_hospitals",
    "private_hospitals",
    "ministry_hospitals",
)


def edition(path, digest, values, check):
    if filehash(path, check) != digest:
        raise ValueError("Unreviewed publication revision")
    if "ministry_hospitals" in values:
        if any(row[1] != sum(row[2:]) for row in JORDAN.values()) or any(
            sum(col) != values[key] for key, col in zip(COLUMNS, zip(*JORDAN.values()))
        ):
            raise ValueError("Governorate mismatch")
    elif (
        "public_hospitals" in values
        and "private_hospitals" in values
        and values["public_hospitals"] + values["private_hospitals"]
        != values["hospitals"]
    ):
        raise ValueError("Sector mismatch")
    if "general_hospitals" in values:
        general, special = map(sum, zip(*PROVINCES.values()))
        if (general, special, general + special) != (
            values["general_hospitals"],
            values["specialized_hospitals"],
            values["hospitals"],
        ):
            raise ValueError("Province mismatch")
    return values


# Verified receipt digests from coverage826b and services827f/g.
REVIEWED = {
    "GASTAT": ("b173f8e82fccc8d26c53d929c06ea01bee737ab9a829751127f94d4c155207d3","2026-12-30T04:18:35.451594+00:00"),
    "Bhutan NSB": ("0571c395dd5b3bb580de4d56c736b9e81a296623304496c1198eda1643a163cb","2026-12-30T10:30:35+00:00"),
    "Brunei DEPS": ("03d55be33c2bc2de14c4c019c5f699b794d75d99612fb32c2bde563a1c9538ce","2026-12-30T10:30:31+00:00"),
    "FCSC": ("a688b6908a9bbeda49a68b6ac50d5d57f1daf9afc97628682f025ccff029c7ea", "2026-12-29T20:05:10.407595+00:00"),
    "Kemenkes": ("4147be8dff206d9d488509287717d912f64a974dd136b0789728a3302bdd1aed", "2026-12-29T20:05:09.083047+00:00"),
    "Jordan DOS": ("374233909f4de1912eda8fdc49b4c413e9abdc9765e9f4fb91a6a67d6bd4684f", "2026-12-29T20:07:56.934426+00:00"),
}


def publications(load, put, audit, check):
    for publisher, (iso, year, ref, url, digest, stats) in EDITIONS.items():
        values = load(
            publisher,
            url,
            "health_pdf",
            lambda p, d=digest, s=stats: edition(p, d, s, check),
        )
        if not values and publisher in REVIEWED and REVIEWED[publisher][0] == digest and any(f["url"]==url for f in audit["failures"]):
            # A previously reviewed table remains available, never mark this as a successful download.
            audit["receipts"][publisher]=dict(url=url,sha256=digest,retrieved=REVIEWED[publisher][1],
                cache="bundled_snapshot",alternative=True,stale=False)
            values=stats
        if not values:
            continue
        audit["receipts"][publisher]["locator"] = ref
        for metric, value in values.items():
            put(metric, publisher, {(iso, year): value})
        regions = {}
        if publisher == "Jordan DOS":
            regions = {area: dict(zip(COLUMNS, row)) for area, row in JORDAN.items()}
        elif publisher == "Kemenkes":
            for area, (general, special) in PROVINCES.items():
                regions[area] = {
                    "general_hospitals": general,
                    "specialized_hospitals": special,
                    "hospitals": general + special,
                }
        elif publisher == "GASTAT":
            regions = {
                "Riyadh": {"hospitals": 115, "private_pharmacies": 3333},
                "Makkah": {"hospitals": 99, "private_pharmacies": 2600},
            }
        for area, items in regions.items():
            for metric, value in items.items():
                audit["regional"].append(
                    {
                        "iso": iso,
                        "area": area,
                        "indicator": metric,
                        "year": year,
                        "value": value,
                        "source": publisher,
                    }
                )
