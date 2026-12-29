var gh = ee.Image('JRC/GHSL/P2023A/GHS_POP/2020').select('population_count');
var wp = ee.Image('WorldPop/GP/100m/pop/MEX_2020').select('population');
var gp = ee.ImageCollection('CIESIN/GPWv411/GPW_UNWPP-Adjusted_Population_Count')
  .filterDate('2020-01-01','2021-01-01').first().select('unwpp-adjusted_population_count');
var zones = ee.FeatureCollection('FAO/GAUL/2015/level2')
  .filter(ee.Filter.eq('ADM0_NAME','Mexico')).filter(ee.Filter.eq('ADM1_NAME','Distrito Federal'));
[wp,gh,gp].forEach(function(im) {
  var r = im.unmask(0,false).rename('obs').addBands(im.mask().unmask(0,false).rename('valid'))
    .addBands(ee.Image.constant(1).rename('all'))
    .reduceRegions({collection:zones,reducer:ee.Reducer.sum(),crs:im.projection()});
  print(r.map(function(f) {
    return ee.Feature(null,{line:ee.List([f.get('ADM2_NAME'),f.get('obs'),f.get('valid'),f.get('all')]).join('|')});
  }).aggregate_array('line').join(';'));
});
var image = gh.toFloat().unmask(-9999,false);
var nativeImage = image.addBands(ee.Image.pixelCoordinates(gh.projection()));
[[29.9,31.18,'EG'],[6.12,49.6,'LU'],[103.83,1.3,'SG']].forEach(function(p) {
  var a = ee.Geometry.Rectangle([p[0],p[1],p[0]+0.015,p[1]+0.015]);
  print(ui.Label(p[2]+' preview',{},image.getDownloadURL({region:a,format:'GEO_TIFF',crs:'EPSG:4326',scale:100})));
  print(ui.Label(p[2]+' native',{},nativeImage.getDownloadURL({region:a,format:'NPY'})));
});
