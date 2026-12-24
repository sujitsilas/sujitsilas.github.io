"""Offline checks with synthetic Garmin activity summaries."""

import unittest
from datetime import date
from unittest.mock import Mock, patch

import running


def run_record(number, meters=1609.344, day="2026-01-01", sport="running", parent=17):
    return {
        "activityId": number, "distance": meters, "startTimeLocal": day + " 12:00:00",
        "activityType": {"typeKey": sport, "parentTypeId": parent},
        "activityName": "Private test activity",
    }


class MileageTests(unittest.TestCase):
    today = date(2026, 12, 23)

    def test_only_runs_this_year_and_no_duplicates(self):
        page = [
            run_record(1), run_record(1), run_record(2, 804.672, sport="trail_running", parent=1),
            run_record(3, day="2025-12-31"), run_record(4, sport="cycling"),
            run_record(5, day="2026-12-24"), run_record(6, day="2026-12-23"),
        ]
        fetch = Mock(return_value=page)
        self.assertAlmostEqual(running.total_miles(self.today, fetch), 2.5)
        fetch.assert_called_once_with({
            "activityType": "running", "startDate": "2026-01-01", "endDate": "2026-12-23",
            "start": 0, "limit": running.PAGE_SIZE,
        })

    def test_reset_in_january(self):
        fetch = Mock(return_value=[])
        self.assertEqual(running.total_miles(date(2027, 1, 1), fetch), 0)
        self.assertEqual(fetch.call_args.args[0]["startDate"], "2027-01-01")

    @patch.object(running, "PAGE_SIZE", 2)
    def test_pages_and_partial_final_page(self):
        fetch = Mock(side_effect=[[run_record(1), run_record(2)], [run_record(3)]])
        self.assertAlmostEqual(running.total_miles(self.today, fetch), 3)
        self.assertEqual(fetch.call_args.args[0]["start"], 2)

    @patch.object(running, "PAGE_SIZE", 1)
    def test_repeated_page_is_an_error(self):
        with self.assertRaises(ValueError):
            running.total_miles(self.today, lambda params: [run_record(1)])

    def test_no_partial_or_invalid_total(self):
        for bad in (None, -1, float("nan"), "1234", float("inf")):
            with self.assertRaises(ValueError):
                running.total_miles(self.today, lambda params: [run_record(1), run_record(2, bad)])
        with self.assertRaises(ValueError):
            running.total_miles(self.today, lambda params: {"error": "Unavailable"})

    def test_render(self):
        self.assertEqual(running.render(running.MARKER, 2026, 1234.56),
                         'id="running-mileage">1,234.6 miles so far in 2026</p>')
        self.assertIn("1.0 mile so far", running.render(running.MARKER, 2026, 1))
        with self.assertRaises(ValueError):
            running.render("", 2026, 1)

    @patch("running.http.client.HTTPSConnection")
    def test_no_redirect_or_error_body_in_logs(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 302
        with self.assertRaisesRegex(SystemExit, "HTTP 302"):
            running.request("GET", "/", "")
        response.read.assert_not_called()
        connection.assert_called_once()


if __name__ == "__main__":
    unittest.main()
