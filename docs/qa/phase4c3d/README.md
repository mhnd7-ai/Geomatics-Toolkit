# 4C.3-D · Proportional symbol verification

[Usage in English and Arabic](../../phase4/proportional.md) · [Local QGIS 3.40.6 host output](host-34006.txt)

The packaged 4C.2 host runs [circle tests](../../../qa/phase4c2/circles.py)
on synthetic 4B point records. All counts here are synthetic. The PNGs below
are unedited QGIS and Qt outputs at 120 dpi. View at 100% to compare pixels.
Set CIRCLE_GALLERY to an empty directory to retain them when running
`qa/phase4c2/host.py --world` with the extracted package on PYTHONPATH.

| Preview | Overlapping features | Below 1 px before / after | Enlarged |
| --- | ---: | ---: | ---: |
| [Automatic, exact areas](exact.png) | 3 | 1 / 1 | 0 |
| [Shared A, 2 mm minimum](shared-a.png) | 3 | 1 / 0 | 1 |
| [Shared B, 2 mm minimum](shared-b.png) | 0 | 4 / 0 | 4 |

The top row contains 1, 1 million, 4 million, zero and NULL. Three lower
circles touch their neighbours with positive overlap in A. At 5 mm maximum
instead of 12 mm, the same anchors yield zero overlaps. The grid tests
each circle against neighbouring cells and stops at the first intersection.
It stores one center and radius per positive feature. Very dense cells with
many tiny separated circles can still require quadratic comparisons.

A peaks at 9 million and B at 4 million. Both share 9 million as reference.
The two shared counts have solid center widths of 17 and 36 px on both
maps and in the key. Full ink excludes antialiased edges. The test allows
less than two pixels of deviation from ideal diameters. Orange and gray
center pixels verify separate zero and missing styles.

![Bilingual QGIS circle key](legend.png)

The [international run](../../../qa/phase4c2/international.py) verifies real
Natural Earth 1:10m Admin 1 boundaries by ISO subdivision code. The same
shared scale (reference 16, maximum 12 mm) gives two circles each at
3, 6 and 9 mm for synthetic counts 1, 4 and 9. QGIS 3.40.6 rendered 4,084
solid blue pixels in aggregate. Source archive SHA-256 is in the host log.

| Country | Region | ISO |
| --- | --- | --- |
| Egypt | North Sinai (Shamal Sina') | EG-SIN |
| Japan | Kagoshima | JP-46 |
| Germany | Saxony (Sachsen) | DE-SN |
| Brazil | Rio Grande do Sul | BR-RS |
| Mexico | Sonora | MX-SON |
| Australia | Western Australia | AU-WA |

The renderer validates categories, anchors and diameter expressions after
QML reload. Negative counts, invalid references, excessive minimum size,
a pre-existing destination and cancellation after legend creation are
negative controls. The source GeoPackage is compared byte for byte.
The existing Thematic acceptance matrix repeats the packaged tests on
3.40.6 and 3.44.16. These checks concern preview exports, not print layouts.
