# Geography matrix

[Deterministic tests](../../../test_geo.py) use local extents, not claimed full country imports.

Area | Local check
---|---
Egypt / Alexandria | 32635 small extent, country-wide geodesic, duplicate Arabic fixture names and exact IDs, plus real [workflow](alexandria.md)
Saudi Arabia / UAE | 32638 / 32640
Italy / Germany | 32633 / 32633
United States / Brazil | 32618 / 32723
Japan / Australia | 32654 / 32756
South Africa / Indonesia | 32735 / 32748
Fiji | Wrapped extent, two-part polygon and two bounded query windows
Polar and equator | UPS north and south, Norway, Svalbard, equal-area and cross-hemisphere advice

Only Egypt had a full live workflow. Island and enclave handling relies on retained multi-geometries and GEOS predicates. National administrative accuracy in other countries has not been validated.
