# Local geographic search

Load the catalog first. Country filtering searches the selected scope, continent and subregion. Region filtering searches the loaded level. Cities require a separate Natural Earth places request. Coordinates use WGS84 longitude first. Search strings are not sent to external geocoders. Country and region names are source text.

NFKD, case folding, Arabic letter handling, combining mark and tatweel removal and decimal conversion generate search keys only. Exact, prefix and substring hits precede similarity suggestions on smaller lists. Compare edition, codes and map before accepting a suggestion. No translation is inferred. Enter remembers single-word country queries in the window. Clear history removes those suggestions and recent countries.
