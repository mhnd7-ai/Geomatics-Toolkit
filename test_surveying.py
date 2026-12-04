import unittest
from surveying import distance, azimuth, polygon_area, forward
class SurveyTests(unittest.TestCase):
    def test_distance(self):
        self.assertEqual(distance((0,0),(3,4)),5)
    def test_azimuth(self):
        self.assertEqual(azimuth((0,0),(1,0)),90)
    def test_area(self):
        self.assertEqual(polygon_area([(0,0),(10,0),(10,10),(0,10)]),100)
    def test_forward(self):
        self.assertAlmostEqual(forward((0,0),10,90)[0],10)
if __name__ == "__main__":
    unittest.main()
