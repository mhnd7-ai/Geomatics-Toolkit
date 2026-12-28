var gh = ee.Image('JRC/GHSL/P2023A/GHS_POP/2020').select('population_count');
var wp = ee.Image('WorldPop/GP/100m/pop/MEX_2020').select('population');
var gp = ee.ImageCollection('CIESIN/GPWv411/GPW_UNWPP-Adjusted_Population_Count')
  .filterDate('2020-01-01','2021-01-01').first().select('unwpp-adjusted_population_count');
var roi = ee.Geometry.Rectangle([-99.39,18.98,-98.80,19.61],null,false);
[wp,gh,gp].forEach(function(im,i) {
  var label = ['wp','gh','gp'][i];
  var pr = im.projection();
  print(label,pr.getInfo().transform.join(','));
  var data = im.rename('pop').toFloat().unmask(-9999,false).addBands(ee.Image.pixelCoordinates(pr));
  print(ui.Label(label,{},data.getDownloadURL({format:'NPY',region:roi})));
});
var zones = ee.FeatureCollection('FAO/GAUL/2015/level2')
  .filter(ee.Filter.eq('ADM0_NAME','Mexico')).filter(ee.Filter.eq('ADM1_NAME','Distrito Federal'));
print(ui.Label('gaul',{},zones.getDownloadURL({format:'geojson',selectors:['ADM2_NAME','.geo']})));
