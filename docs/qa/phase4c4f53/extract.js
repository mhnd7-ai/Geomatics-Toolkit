// Paste into the Earth Engine Code Editor. Read-only, no Drive exports.
// Each line is country | unit | observed population | valid weight | total weight.
var countries = ['Luxembourg', 'Liechtenstein', 'Singapore'];
var mexico = ['Aguascalientes', 'Distrito Federal', 'Morelos', 'Queretaro', 'Tlaxcala'];
function measure(pop, level, names, country) {
  var key = 'ADM' + level + '_NAME';
  var zones = ee.FeatureCollection('FAO/GAUL/2015/level' + level)
    .filter(ee.Filter.inList(key, names));
  if (country) zones = zones.filter(ee.Filter.eq('ADM0_NAME', country));
  var counts = pop.unmask(0, false).rename('observed')
    .addBands(pop.mask().unmask(0, false).rename('valid'))
    .addBands(ee.Image.constant(1).rename('all'));
  var rows = counts.reduceRegions({
    collection: zones, reducer: ee.Reducer.sum(), crs: pop.projection(), tileScale: 4
  });
  print(rows.map(function(f) {
    return ee.Feature(null, {line: ee.List([f.get('ADM0_NAME'), f.get(key),
      f.get('observed'), f.get('valid'), f.get('all')]).join('|')});
  }).aggregate_array('line').join(';'));
}
var ghsl = ee.Image('JRC/GHSL/P2023A/GHS_POP/2020').select('population_count');
measure(ghsl, 0, countries);
measure(ghsl, 1, mexico.concat(['Alexandria', 'Kagawa', 'Saarland', 'Goa', 'Gauteng']));
var gpw = ee.ImageCollection('CIESIN/GPWv411/GPW_UNWPP-Adjusted_Population_Count')
  .filterDate('2020-01-01', '2021-01-01').first().select('unwpp-adjusted_population_count');
measure(gpw, 0, countries);
measure(gpw, 1, mexico, 'Mexico');
var wp = ee.ImageCollection('WorldPop/GP/100m/pop').filter(ee.Filter.eq('year', 2020));
['LUX', 'LIE', 'SGP', 'MEX'].forEach(function(k, i) {
  var selected = wp.filter(ee.Filter.eq('country', k));
  print(k, selected.size()); // Require one image before using its sums.
  var pop = selected.first().select('population');
  if (i === 3) measure(pop, 1, mexico, 'Mexico');
  else measure(pop, 0, [countries[i]]);
});
