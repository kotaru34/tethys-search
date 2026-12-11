import unittest
from tethys_quality.resource_audit import cpu_ticks,cpu_interval,ResourceAggregate,ResourceSampler


class ResourceSamplingTests(unittest.TestCase):
    def test_cpu_counter_math_excludes_guest_double_count(self):
        a=cpu_ticks("cpu  100 0 20 1000 10 5 5 0 100 0\ncpu0 0 0 0 0 0 0 0 0")
        b=cpu_ticks("cpu  120 0 30 1060 20 5 5 0 120 0")
        r=cpu_interval(a,b)
        self.assertEqual(r["busy_pct"],30.0)
        self.assertEqual(r["iowait_pct"],10.0)
        self.assertIsNone(cpu_interval(b,a))
        self.assertIsNone(cpu_interval(a,a))
        self.assertIsNone(cpu_ticks("cpu 1 2"))

    def test_aggregate_preserves_sampled_extrema_and_weighted_cpu(self):
        aggregate=ResourceAggregate()
        def row(mem,swap,disk,psi):
            return {"memory_mib":{"MemAvailable":mem,"SwapFree":swap},"disk_free_mib":disk,
                    "pressure":{"memory":{"some":{"avg10":psi}}}}
        aggregate.observe(row(2000,400,3000,0.1),(0,0,0,0,0,0,0,0))
        aggregate.observe(row(1000,300,2900,2.1),(30,0,0,60,10,0,0,0))
        aggregate.observe(row(1800,390,3000,0.2),(40,0,0,240,20,0,0,0))
        r=aggregate.report()
        self.assertEqual(r["samples"],3)
        self.assertEqual(r["minimum_mib"],{"MemAvailable":1000,"SwapFree":300,"disk_free_mib":2900})
        self.assertEqual(r["maximum_pressure_avg10_pct"],{"memory_some_avg10_pct":2.1})
        self.assertEqual(r["cpu"]["mean_busy_pct"],13.33)
        self.assertEqual(r["cpu"]["peak_sample_busy_pct"],30.0)

    def test_context_samples_even_on_exception_and_joins(self):
        sampler=ResourceSampler(interval=0.1,max_samples=4,reader=lambda:{"memory_mib":{"MemAvailable":100}},
                                tick_reader=lambda:(0,0,0,0,0,0,0,0))
        with self.assertRaisesRegex(RuntimeError,"fixture"):
            with sampler:
                raise RuntimeError("fixture")
        self.assertTrue(sampler.result["complete"])
        self.assertGreaterEqual(sampler.result["samples"],2)
        self.assertFalse(sampler.thread.is_alive())

    def test_sample_failure_is_not_reported_complete(self):
        def fail():
            raise OSError("fixture")
        with ResourceSampler(reader=fail) as sampler:
            pass
        self.assertFalse(sampler.result["complete"])
        self.assertEqual(sampler.result["failed_samples"],2)
        self.assertNotIn("fixture",str(sampler.result))

    def test_metrics_availability_not_inferred_from_empty_reader(self):
        with ResourceSampler(interval=0.1,max_samples=2,reader=lambda:{},tick_reader=lambda:None) as sampler:
            pass
        self.assertTrue(sampler.result["complete"])
        self.assertEqual(sampler.result["samples"],2)
        self.assertFalse(any(sampler.result["metrics_observed"].values()))
        self.assertEqual(sampler.result["cpu"],{"intervals":0})

    def test_real_linux_snapshot_has_bounded_metrics(self):
        from tethys_quality.resource_audit import snapshot
        row=snapshot()
        self.assertGreater(row["memory_mib"]["MemTotal"],0)
        self.assertGreaterEqual(row["memory_mib"]["MemAvailable"],0)
        self.assertGreaterEqual(row["disk_free_mib"],0)
