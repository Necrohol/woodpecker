#!/usr/bin/env python3
"""Convert a conservative subset of systemd timer calendars to cron fields."""

import argparse
import re
from pathlib import Path


ALIASES = {
    "minutely": "* * * * *",
    "hourly": "0 * * * *",
    "daily": "0 0 * * *",
    "weekly": "0 0 * * 1",
    "monthly": "0 0 1 * *",
    "quarterly": "0 0 1 1,4,7,10 *",
    "yearly": "0 0 1 1 *",
    "annually": "0 0 1 1 *",
}
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_NUMBERS = {
    "mon": ("mon", "monday"),
    "tue": ("tue", "tues", "tuesday"),
    "wed": ("wed", "wednesday"),
    "thu": ("thu", "thur", "thurs", "thursday"),
    "fri": ("fri", "friday"),
    "sat": ("sat", "saturday"),
    "sun": ("sun", "sunday"),
}
WEEKDAY_CRON = {
    spelling: str(index + 1 if index < 6 else 0)
    for index, day in enumerate(WEEKDAYS)
    for spelling in WEEKDAY_NUMBERS[day.lower()]
}


def _numeric_field(value: str, minimum: int, maximum: int, name: str) -> str:
    if value == "*":
        return "*"

    fields = []
    for item in value.split(","):
        if ".." in item:
            parts = item.split("..")
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                raise ValueError(f"Unsupported {name} field: {value!r}")
            start, end = map(int, parts)
            if start > end:
                raise ValueError(f"Wrapping {name} ranges are not supported")
            if start < minimum or end > maximum:
                raise ValueError(f"{name} value out of range: {value!r}")
            fields.append(f"{start}-{end}")
        elif item.isdigit():
            number = int(item)
            if not minimum <= number <= maximum:
                raise ValueError(f"{name} value out of range: {value!r}")
            fields.append(str(number))
        else:
            raise ValueError(f"Unsupported {name} field: {value!r}")
    return ",".join(fields)


def _weekday_field(value: str) -> str:
    fields = []
    for item in value.split(","):
        if ".." in item:
            parts = item.split("..")
            if len(parts) != 2:
                raise ValueError(f"Unsupported weekday field: {value!r}")
            start, end = (part.lower() for part in parts)
            if start not in WEEKDAY_CRON or end not in WEEKDAY_CRON:
                raise ValueError(f"Unsupported weekday field: {value!r}")
            start_index = next(
                i for i, day in enumerate(WEEKDAYS)
                if start in WEEKDAY_NUMBERS[day.lower()]
            )
            end_index = next(
                i for i, day in enumerate(WEEKDAYS)
                if end in WEEKDAY_NUMBERS[day.lower()]
            )
            index = start_index
            while True:
                day = WEEKDAYS[index].lower()
                fields.append(WEEKDAY_CRON[day])
                if index == end_index:
                    break
                index = (index + 1) % len(WEEKDAYS)
        else:
            day = item.lower()
            if day not in WEEKDAY_CRON:
                raise ValueError(f"Unsupported weekday field: {value!r}")
            fields.append(WEEKDAY_CRON[day])
    return ",".join(dict.fromkeys(fields))


def calendar_to_cron(value: str) -> str:
    value = value.strip()
    alias = ALIASES.get(value.lower())
    if alias:
        return alias

    tokens = value.split()
    if not tokens:
        raise ValueError("Empty OnCalendar value")

    time_value = tokens[-1]
    time_match = re.fullmatch(r"(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?", time_value)
    if not time_match:
        raise ValueError(f"Unsupported systemd time: {time_value!r}")
    hour, minute, second = time_match.groups()
    hour, minute = int(hour), int(minute)
    second = int(second or 0)
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        raise ValueError(f"Time out of range: {time_value!r}")
    if second != 0:
        raise ValueError("Cron has minute precision; non-zero seconds are lossy")

    remaining = tokens[:-1]
    weekday = "*"
    date = "*-*-*"
    if len(remaining) == 1:
        token = remaining[0]
        if re.fullmatch(r"[^-]+-[^-]+-[^-]+", token):
            date = token
        else:
            weekday = _weekday_field(token)
    elif len(remaining) == 2:
        weekday = _weekday_field(remaining[0])
        date = remaining[1]
    elif remaining:
        raise ValueError(f"Unsupported OnCalendar expression: {value!r}")

    date_match = re.fullmatch(r"([^-\s]+)-([^-\s]+)-([^-\s]+)", date)
    if not date_match:
        raise ValueError(f"Unsupported calendar date: {date!r}")
    year, month, day = date_match.groups()
    if year != "*":
        raise ValueError("Cron cannot represent a specific year")
    month_field = _numeric_field(month, 1, 12, "month")
    day_field = _numeric_field(day, 1, 31, "day")
    if weekday != "*" and day_field != "*":
        raise ValueError(
            "Cron treats restricted day-of-month and weekday fields as OR; "
            "this systemd schedule requires both"
        )

    return f"{minute} {hour} {day_field} {month_field} {weekday}"


def timer_to_cron(contents: str) -> list[str]:
    schedules = []
    in_timer_section = False
    timer_section_found = False

    for line_number, raw_line in enumerate(contents.splitlines(), start=1):
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_timer_section = line.lower() == "[timer]"
            timer_section_found |= in_timer_section
            continue
        if not in_timer_section:
            continue
        if "=" not in line:
            raise ValueError(f"Malformed timer setting on line {line_number}")

        key, value = (part.strip() for part in line.split("=", 1))
        if key == "OnCalendar":
            if value:
                schedules.append(calendar_to_cron(value))
            else:
                schedules.clear()
        elif key in {"Unit", "Description"}:
            continue
        elif key == "Persistent":
            if value.lower() != "false":
                raise ValueError("Persistent timers have no direct cron equivalent")
        elif key == "AccuracySec":
            if value not in {"1min", "1m", "60s"}:
                raise ValueError("Custom AccuracySec is not represented by cron")
        elif key == "RandomizedDelaySec":
            if value not in {"0", "0s"}:
                raise ValueError("RandomizedDelaySec is not represented by cron")
        elif key in {
            "FixedRandomDelay",
            "WakeSystem",
            "RemainAfterElapse",
            "DeferReactivation",
        }:
            if value.lower() != "false":
                raise ValueError(f"{key} is not represented by cron")
        else:
            raise ValueError(f"Unsupported timer setting {key!r}")

    if not timer_section_found:
        raise ValueError("No [Timer] section found")
    if not schedules:
        raise ValueError("No supported OnCalendar schedule found")
    return schedules


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timer_file", type=Path)
    args = parser.parse_args()
    try:
        schedules = timer_to_cron(args.timer_file.read_text())
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("\n".join(schedules))


if __name__ == "__main__":
    main()
