"""Educational planar surveying tools; use projected coordinates in metres."""
import math

def distance(a, b):
    return math.hypot(b[0]-a[0], b[1]-a[1])

def azimuth(a, b):
    if a == b:
        raise ValueError("Coincident points")
    return math.degrees(math.atan2(b[0]-a[0], b[1]-a[1])) % 360

def polygon_area(points):
    if len(points) < 3:
        raise ValueError("At least three vertices required")
    return abs(sum(x*v-u*y for (x,y),(u,v) in zip(points,points[1:]+points[:1])))/2

def forward(point, length, bearing):
    if length < 0:
        raise ValueError("Negative distance")
    r = math.radians(bearing)
    return point[0]+length*math.sin(r), point[1]+length*math.cos(r)
