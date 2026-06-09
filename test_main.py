import unittest
import pymysql
from main import ramp_steps, percentiles, is_breakdown, is_fatal


class TestRampSteps(unittest.TestCase):
    def test_linear_increment(self):
        self.assertEqual(ramp_steps(2, 2, 8), [2, 4, 6, 8])

    def test_irregular_step(self):
        self.assertEqual(ramp_steps(1, 3, 10), [1, 4, 7, 10])

    def test_ceiling_boundary(self):
        self.assertEqual(ramp_steps(2, 4, 9), [2, 6])

    def test_start_exceeds_max(self):
        self.assertEqual(ramp_steps(5, 2, 3), [5])


class TestPercentiles(unittest.TestCase):
    def test_known_distribution(self):
        p50, p95, p99 = percentiles([10, 20, 30, 40, 50, 60, 70, 80, 90, 100])
        self.assertEqual(p50, 55.0)
        self.assertEqual(p95, 100.0)
        self.assertEqual(p99, 100.0)

    def test_single_element(self):
        self.assertEqual(percentiles([42]), (42.0, 42.0, 42.0))

    def test_empty(self):
        self.assertEqual(percentiles([]), (0.0, 0.0, 0.0))

    def test_two_elements(self):
        p50, p95, p99 = percentiles([10, 20])
        self.assertEqual(p50, 15.0)
        self.assertEqual(p99, 20.0)


class TestIsBreakdown(unittest.TestCase):
    def test_latency_over_3x(self):
        self.assertEqual(is_breakdown(100, 30, False), "latency")

    def test_under_threshold(self):
        self.assertIsNone(is_breakdown(89, 30, False))

    def test_exact_3x(self):
        self.assertEqual(is_breakdown(90, 30, False), "latency")

    def test_error_present(self):
        self.assertEqual(is_breakdown(50, 30, True), "error")


class TestIsFatal(unittest.TestCase):
    def test_too_many_connections(self):
        self.assertTrue(is_fatal(pymysql.err.OperationalError(1040, "too many connections")))

    def test_deadlock(self):
        self.assertTrue(is_fatal(pymysql.err.OperationalError(1213, "deadlock found")))

    def test_server_gone_away(self):
        self.assertTrue(is_fatal(pymysql.err.OperationalError(2006, "MySQL server has gone away")))

    def test_ordinary_sql_error(self):
        self.assertFalse(is_fatal(pymysql.err.OperationalError(1054, "Unknown column")))

    def test_timeout_in_message(self):
        self.assertTrue(is_fatal(pymysql.err.OperationalError(9999, "connection timed out")))

    def test_non_operational_error(self):
        self.assertFalse(is_fatal(ValueError("not a DB error")))


if __name__ == "__main__":
    unittest.main()
