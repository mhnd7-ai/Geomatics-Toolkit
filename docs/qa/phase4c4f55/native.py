from osgeo import gdal
import numpy as np,sys
from pathlib import Path
root=Path(sys.argv[1])
for name,x,y,w,h,proj in [('wp',-118.407916692,32.718750896,.0008333333300120933,-.0008333333299885455,'EPSG:4326'),('gh',-18041000,9000000,100,-100,'ESRI:54009'),('gp',-180,90.00000000001157,.00833333333333387,-.00833333333333387,'EPSG:4326')]:
 a=np.load(root/(name+'.npy'))
 m,n=a.shape
 i,j=a['x'][0,0]-.5,a['y'][0,0]-.5
 assert np.max(abs(a['x']-i-.5-np.arange(n)))<1e-4 and np.max(abs(a['y']-j-.5-np.arange(m)[:,None]))<1e-4
 ds=gdal.GetDriverByName('GTiff').Create(str(root/(name+'.tif')),n,m,1,gdal.GDT_Float32,options=['COMPRESS=DEFLATE','PREDICTOR=3'])
 ds.SetGeoTransform((x+i*w,w,0,y+j*h,0,h));ds.SetProjection(proj)
 ds.GetRasterBand(1).SetNoDataValue(-9999);ds.GetRasterBand(1).WriteArray(a['pop']);ds=None
