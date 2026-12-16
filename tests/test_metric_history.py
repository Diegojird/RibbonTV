import unittest
from core.metric_history import MetricHistory, percentage


class MetricHistoryTests(unittest.TestCase):
    def test_first_cpu_sample_and_real_values(self):
        h = MetricHistory()
        h.append(None, 79.2, 42.0, 10)
        h.append(27.6, 78.4, 42.1, 13)
        self.assertEqual(h.segments("cpu", 60, 13), [[(13, 27.6)]])
        self.assertEqual(h.segments("ram", 60, 13), [[(10, 79.2), (13, 78.4)]])
        self.assertEqual(h.segments("disk", 60, 13), [[(10, 42.0), (13, 42.1)]])

    def test_pause_and_no_interpolation(self):
        h = MetricHistory()
        h.append(10, 20, 30, 10)
        h.append(11, 21, 31, 13)
        h.append(80, 40, 45, 45)
        self.assertEqual(h.segments("cpu", 60, 45),
                         [[(10, 10.0), (13, 11.0)], [(45, 80.0)]])

    def test_explicit_failed_read_separates_even_short_gap(self):
        h = MetricHistory()
        h.append(10, 20, 30, 10)
        h.gap(12)
        h.gap(13)
        h.append(11, 21, 31, 14)
        self.assertEqual(len(h.samples), 3)
        self.assertEqual(h.segments("ram", 60, 14), [[(10, 20.0)], [(14, 21.0)]])

    def test_window_range_and_future_values_excluded(self):
        h = MetricHistory()
        for t in (10, 70, 100, 120):
            h.append(t / 2, 80, 40, t)
        self.assertEqual(h.segments("cpu", 60, 100), [[(70, 35.0)], [(100, 50.0)]])
        self.assertEqual(len(h.segments("cpu", 300, 120)), 4)

    def test_history_bounded_and_retention(self):
        h = MetricHistory(max_samples=3)
        for t in (1, 2, 3, 4):
            h.append(1, 2, 3, t)
        self.assertEqual([s.at for s in h.samples], [2, 3, 4])
        h.append(1, 2, 3, 305)
        self.assertEqual([s.at for s in h.samples], [305])
        h.clear()
        self.assertEqual(h.segments("cpu", 60, 305), [])

    def test_invalid_data_not_invented(self):
        for invalid in (None, -1, 101, float("nan"), float("inf")):
            self.assertIsNone(percentage(invalid))
        self.assertEqual(percentage(0), 0)
        self.assertEqual(percentage(100), 100)
        h = MetricHistory()
        h.append(150, 70, -10, 1)
        self.assertEqual(h.segments("cpu", 60, 1), [])
        self.assertEqual(h.segments("disk", 60, 1), [])

    def test_reject_invalid_timestamps_and_windows(self):
        h = MetricHistory()
        h.append(1, 2, 3, 10)
        for at in (9, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                h.append(1, 2, 3, at)
        with self.assertRaises(ValueError):
            h.segments("unknown", 60, 10)
        with self.assertRaises(ValueError):
            h.segments("cpu", 0, 10)


if __name__ == "__main__":
    unittest.main()
