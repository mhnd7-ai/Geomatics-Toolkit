# Statistical classification · 4C.3-A

Call the [standalone module](../../survey_tools/classification.py) after [thematic planning](thematic.md). The caller is responsible for field meaning, units, negative-count rejection, and translating QGIS null variants to Python None. This API does not choose a renderer, open a project or alter a source.

```python
from survey_tools.classification import classify

fit = classify([None, 0, 1, 1, 3, 7], "manual", classes=3, breaks=[1, 3], precision=1)
assert fit.boundaries == (0, 1, 3, 7)
assert fit.counts == (3, 1, 1)
assert fit.index(1) == 0 and fit.index(7) == 2
assert fit.missing == 1 and fit.valid == 5
```

## Contract

- Supply an iterable of native int or float values in finite binary64 range. None and whitespace-only strings count as missing. Other types (including bool and numeric text), nonfinite numbers and out-of-range integers count as invalid. Both totals are reported separately. No imputation. Convert other numeric types explicitly with appropriate precision checks.
- The immutable result includes minimum, maximum, mean, median, population_stddev, valid, missing, invalid, method, requested_classes, effective_classes, boundaries, counts, precision, labels, warnings, approximate and status. No observations yields no classes and undefined statistics (None). A constant has one closed singleton interval. Manual cuts cannot be fitted to a constant.
- Use index(value) for zero-based membership. Invalid, missing and out-of-domain inputs return None. The first interval is [minimum, upper], then (previous upper, upper]. An initial repeated boundary denotes a singleton minimum. Never reconstruct numeric cuts from labels. Requested precision (0–17, default 2) is a minimum. Distinct edges which round to the same number increase the displayed decimal places automatically, with a warning. Beyond 17 places, use round-trip notation. A true singleton keeps its equal endpoints. Warnings identify single-class results and list one-based empty intervals.
- Choose 2–12 classes. Automatic methods start with k capped by distinct count. Preserve requested widths or user cuts even across empty gaps. Retain and flag empty classes. Repeated cuts collapse and cuts reaching the maximum do not create extra classes. Inspect warnings before consumption.
- Pass check as a no-argument callback that raises to cancel, following thematic.plan. Checks run during ingestion, moments, aggregation and optimization. Python sorting is a single synchronous operation. Dispatch large fits to workers. The API copies numeric values and does not require QGIS or external packages.

## Definitions

Method | Rule
---|---
equal_interval | Interior cuts at min + i(max − min)/k, for i from 1 to k−1. Keep the last interior cut below the maximum when rounding adjacent floats.
quantile | Inverse empirical CDF (nearest rank). Use the one-based observation ceil(i n/k). Never split equal values, even if class frequencies become unequal.
jenks | Minimize within-class sum of squared deviations, with observed upper bounds. Earliest final split wins equal costs, recursively.
standard_deviation | Interior cuts at mean + (i − k/2) × std_interval × population SD. Default step 1, positive finite only. Even k includes the mean. Keep cuts in [min, max). Outlying tails extend to the observed extrema.
pretty | Use a zero-anchored decimal grid with step from 1, 2, 2.5, 5 times powers of ten. Take the finest candidate covering the observed range in at most k intervals. Clip outer limits to observed extrema. This is a defined grid convention, not a promise of identical R or QGIS defaults.
manual | Supply exactly classes−1 finite, strictly increasing interior upper bounds as a list or tuple. External endpoints are fixed. Reject overlapping, repeated or malformed input instead of reordering it.

## Numerical and resource limits

Accumulate exact integer sums and squares on a common power-of-two grid. Average the two central observations for an even median. Compute population SD with denominator n using an 80-digit decimal square root before float conversion. Full-data statistics do not use rounded labels or sampled observations. Ordinary non-integral outputs use binary64. For absolute internal cuts at least 2^52, all supported observations at that magnitude are integral, so use an integer floor for right-closed membership. Status "exact" means no candidate aggregation, not unlimited floating-point resolution.

For sorted observations, a block with sum S, squared sum Q and weight w costs Q − S²/w. The recurrence selects the minimum of previous-row loss plus the last block loss over nonempty partitions. Ordered one-dimensional squared-error costs have monotone optimal split indices, allowing divide-and-conquer evaluation. Prefix moments and rational costs avoid cancellation and unstable tie breaking. Up to 512 distinct values, every valid split is available. Above that, retain minimum and maximum runs and divide the remaining distinct runs into 510 adjacent groups of near-equal distinct-value counts. Optimize only at group edges using original weights and moments. Status becomes "approximate". There is no universal approximation error guarantee.

For n valid observations and u distinct values, sorting costs O(n log n) time and O(n) storage. Jenks adds O(u log n + k m log m) operations and O(k m) auxiliary space, m = min(u, 512). Integer arithmetic cost depends on bit width. Lookup is O(log k). [Benchmarks and tests](../qa/phase4c3a/README.md).
