from datetime import datetime, timedelta, timezone as dt_timezone

from django.test import SimpleTestCase

from routing.services.geo import (
    cumulative_distances_miles,
    generate_checkpoints,
    haversine_miles,
    iso_utc,
    parse_iso_datetime,
)

DEPARTURE = "2026-12-17T08:00:00Z"


def _parse(iso_text):
    return datetime.fromisoformat(iso_text.replace("Z", "+00:00"))


class GeoTests(SimpleTestCase):
    def test_haversine_one_degree_of_latitude(self):
        # One degree of latitude is ~69.09 statute miles everywhere.
        self.assertAlmostEqual(haversine_miles(40.0, -75.0, 41.0, -75.0), 69.09, delta=0.2)

    def test_haversine_is_symmetric_and_zero_for_same_point(self):
        self.assertEqual(haversine_miles(40.0, -75.0, 40.0, -75.0), 0.0)
        a = haversine_miles(40.0, -75.0, 41.0, -74.0)
        b = haversine_miles(41.0, -74.0, 40.0, -75.0)
        self.assertAlmostEqual(a, b, places=9)

    def test_parse_iso_datetime_handles_z_and_offsets(self):
        utc = parse_iso_datetime("2026-12-17T08:00:00Z")
        offset = parse_iso_datetime("2026-12-17T03:00:00-05:00")
        self.assertEqual(utc, offset)
        self.assertEqual(utc.tzinfo, dt_timezone.utc)
        self.assertEqual(iso_utc(offset), "2026-12-17T08:00:00Z")

    def test_cumulative_distances(self):
        geometry = [[40.0, -75.0], [41.0, -75.0], [42.0, -75.0]]
        cumulative = cumulative_distances_miles(geometry)
        self.assertEqual(len(cumulative), 3)
        self.assertEqual(cumulative[0], 0.0)
        self.assertAlmostEqual(cumulative[2], cumulative[1] * 2, places=6)


class CheckpointGenerationTests(SimpleTestCase):
    def setUp(self):
        self.geometry = [[40.0, -75.0], [40.0, -73.0]]
        self.total = cumulative_distances_miles(self.geometry)[-1]
        self.duration_seconds = 7200.0

    def _checkpoints(self, interval):
        return generate_checkpoints(self.geometry, interval, DEPARTURE, self.duration_seconds)

    def test_interval_sizes(self):
        for interval in (10, 25, 50):
            with self.subTest(interval=interval):
                checkpoints = self._checkpoints(interval)
                expected_count = len([d for d in self._range(0, self.total, interval)]) + 1
                self.assertEqual(len(checkpoints), expected_count)
                # All non-final checkpoints are spaced exactly by the interval.
                for cp in checkpoints[:-1]:
                    self.assertAlmostEqual(cp["distance_from_origin_miles"] % interval, 0.0, delta=0.011)

    @staticmethod
    def _range(start, stop, step):
        values = []
        d = start
        while d < stop - 1e-9:
            values.append(d)
            d += step
        return values

    def test_first_and_last_checkpoints(self):
        checkpoints = self._checkpoints(25)
        first, last = checkpoints[0], checkpoints[-1]
        self.assertEqual((first["lat"], first["lon"]), (40.0, -75.0))
        self.assertEqual((last["lat"], last["lon"]), (40.0, -73.0))
        self.assertEqual(first["distance_from_origin_miles"], 0.0)
        self.assertAlmostEqual(last["distance_from_origin_miles"], round(self.total, 2), places=2)
        self.assertEqual(last["segment_miles"], 0.0)

    def test_segments_sum_to_total_distance(self):
        for interval in (10, 25, 50):
            with self.subTest(interval=interval):
                checkpoints = self._checkpoints(interval)
                segment_sum = sum(cp["segment_miles"] for cp in checkpoints)
                self.assertAlmostEqual(segment_sum, self.total, delta=0.15)

    def test_checkpoint_indices_are_sequential(self):
        checkpoints = self._checkpoints(25)
        self.assertEqual([cp["index"] for cp in checkpoints], list(range(1, len(checkpoints) + 1)))

    def test_arrival_times_follow_distance_progression(self):
        departure = _parse(DEPARTURE)
        checkpoints = self._checkpoints(25)
        for cp in checkpoints:
            fraction = cp["distance_from_origin_miles"] / self.total
            expected_eta = departure + timedelta(seconds=self.duration_seconds * fraction)
            actual_eta = _parse(cp["eta_iso"])
            self.assertAlmostEqual(
                abs((actual_eta - expected_eta).total_seconds()), 0.0, delta=2.0
            )

    def test_last_checkpoint_arrival_equals_trip_arrival(self):
        departure = _parse(DEPARTURE)
        checkpoints = self._checkpoints(10)
        last_eta = _parse(checkpoints[-1]["eta_iso"])
        expected_arrival = departure + timedelta(seconds=self.duration_seconds)
        self.assertAlmostEqual(abs((last_eta - expected_arrival).total_seconds()), 0.0, delta=1.0)

    def test_arrival_times_are_monotonic(self):
        checkpoints = self._checkpoints(10)
        etas = [_parse(cp["eta_iso"]) for cp in checkpoints]
        for earlier, later in zip(etas, etas[1:]):
            self.assertLessEqual(earlier, later)

    def test_interpolation_midpoint_on_straight_line(self):
        checkpoints = self._checkpoints(50)
        # The second checkpoint sits ~50 miles east of the origin along latitude 40.
        second = checkpoints[1]
        self.assertAlmostEqual(second["lat"], 40.0, places=4)
        self.assertGreater(second["lon"], -75.0)
        self.assertLess(second["lon"], -73.0)
        self.assertAlmostEqual(
            haversine_miles(40.0, -75.0, second["lat"], second["lon"]), 50.0, delta=0.1
        )

    def test_interval_landing_exactly_on_destination_does_not_duplicate(self):
        # 2-degree longitude at lat 0 = 2 * 69.09 * ... use equator where 1 deg lon = 69.09 mi.
        geometry = [[0.0, 0.0], [0.0, 0.7237]]
        total = cumulative_distances_miles(geometry)[-1]
        checkpoints = generate_checkpoints(geometry, 25, DEPARTURE, 3600)
        # No two checkpoints share the same distance.
        distances = [cp["distance_from_origin_miles"] for cp in checkpoints]
        self.assertEqual(len(distances), len(set(distances)))
        self.assertAlmostEqual(distances[-1], round(total, 2), places=2)

    def test_multisegment_geometry_checkpoints_lie_on_route(self):
        geometry = [[40.0, -75.0], [40.0, -74.0], [41.0, -74.0]]
        checkpoints = generate_checkpoints(geometry, 10, DEPARTURE, 5400)
        for cp in checkpoints:
            on_horizontal = abs(cp["lat"] - 40.0) < 1e-3 and -75.0 <= cp["lon"] <= -74.0
            on_vertical = abs(cp["lon"] + 74.0) < 1e-3 and 40.0 <= cp["lat"] <= 41.0
            self.assertTrue(on_horizontal or on_vertical, msg=f"Checkpoint off route: {cp}")

    def test_invalid_inputs_raise(self):
        with self.assertRaises(ValueError):
            generate_checkpoints([[40.0, -75.0]], 25, DEPARTURE, 3600)
        with self.assertRaises(ValueError):
            generate_checkpoints(self.geometry, 0, DEPARTURE, 3600)

    def test_departure_with_non_utc_offset_is_converted(self):
        checkpoints = generate_checkpoints(self.geometry, 50, "2026-12-17T03:00:00-05:00", 3600)
        self.assertEqual(checkpoints[0]["eta_iso"], "2026-12-17T08:00:00Z")
