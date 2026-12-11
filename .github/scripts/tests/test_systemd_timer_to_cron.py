import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "systemd-timer-to-cron.py"
SPEC = importlib.util.spec_from_file_location("systemd_timer_to_cron", SCRIPT)
systemd_timer_to_cron = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(systemd_timer_to_cron)


class CalendarConversionTests(unittest.TestCase):
    def test_calendar_aliases(self):
        self.assertEqual(systemd_timer_to_cron.calendar_to_cron("weekly"), "0 0 * * 1")
        self.assertEqual(systemd_timer_to_cron.calendar_to_cron("quarterly"), "0 0 1 1,4,7,10 *")

    def test_daily_time_and_weekday_range(self):
        self.assertEqual(
            systemd_timer_to_cron.calendar_to_cron("*-*-* 08:15:00"),
            "15 8 * * *",
        )
        self.assertEqual(
            systemd_timer_to_cron.calendar_to_cron("Mon..Fri *-*-* 08:15"),
            "15 8 * * 1,2,3,4,5",
        )

    def test_specific_month_and_day(self):
        self.assertEqual(
            systemd_timer_to_cron.calendar_to_cron("*-4-10 02:30:00"),
            "30 2 10 4 *",
        )

    def test_long_weekday_names_and_rejects_partial_names(self):
        self.assertEqual(
            systemd_timer_to_cron.calendar_to_cron("Monday..Friday 08:15"),
            "15 8 * * 1,2,3,4,5",
        )
        with self.assertRaises(ValueError):
            systemd_timer_to_cron.calendar_to_cron("Monsoon 08:15")

    def test_weekday_range_can_cross_sunday(self):
        self.assertEqual(
            systemd_timer_to_cron.calendar_to_cron("Sat..Mon 08:15"),
            "15 8 * * 6,0,1",
        )

    def test_rejects_nonzero_seconds_and_explicit_year(self):
        for expression in ("*-*-* 08:15:01", "2027-*-* 08:15:00"):
            with self.subTest(expression=expression):
                with self.assertRaises(ValueError):
                    systemd_timer_to_cron.calendar_to_cron(expression)

    def test_rejects_cron_day_of_month_or_weekday_mismatch(self):
        with self.assertRaisesRegex(ValueError, "OR"):
            systemd_timer_to_cron.calendar_to_cron("Mon *-*-10 08:15")


class TimerUnitTests(unittest.TestCase):
    def test_multiple_schedules_and_safe_defaults(self):
        contents = """
[Timer]
OnCalendar=Mon..Fri *-*-* 08:15:00
OnCalendar=*-*-* 12:00:00
Persistent=false
AccuracySec=1min
"""
        self.assertEqual(
            systemd_timer_to_cron.timer_to_cron(contents),
            ["15 8 * * 1,2,3,4,5", "0 12 * * *"],
        )

    def test_rejects_persistent_and_relative_timers(self):
        for contents in (
            "[Timer]\nOnCalendar=daily\nPersistent=true\n",
            "[Timer]\nOnBootSec=5min\nOnCalendar=daily\n",
        ):
            with self.subTest(contents=contents):
                with self.assertRaises(ValueError):
                    systemd_timer_to_cron.timer_to_cron(contents)

    def test_empty_oncalendar_resets_previous_values(self):
        self.assertEqual(
            systemd_timer_to_cron.timer_to_cron(
                "[Timer]\nOnCalendar=daily\nOnCalendar=\nOnCalendar=hourly\n"
            ),
            ["0 * * * *"],
        )


if __name__ == "__main__":
    unittest.main()
