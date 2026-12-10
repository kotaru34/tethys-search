import unittest
from tethys_quality.resource_audit import memory_mib,pressure

class ResourceTests(unittest.TestCase):
    def test_memory_fixed_keys(self):
        self.assertEqual(memory_mib("MemTotal: 6291456 kB\nMemAvailable: 3145728 kB\nOther: 123 kB\n"),{"MemTotal":6144,"MemAvailable":3072})
    def test_pressure_fixed_fields(self):
        self.assertEqual(pressure("some avg10=1.25 avg60=2.00 avg300=0.01 total=123\nfull avg10=nan avg60=101 avg300=0\n"),{"some":{"avg10":1.25,"avg60":2.0,"avg300":0.01},"full":{"avg300":0.0}})
