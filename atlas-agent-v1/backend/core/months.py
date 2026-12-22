"""Month arithmetic on "YYYY-MM" text, the form every volume table uses. One home for it (the pages each had a copy)."""
import calendar


def days_in(month):
    """The days in a month: "2024-02" -> 29."""
    return calendar.monthrange(int(month[:4]), int(month[5:7]))[1]


def shift(month, k):
    """The month k months after `month` (k may be negative): shift("2024-11", 3) -> "2025-02"."""
    y, m = divmod(int(month[:4]) * 12 + int(month[5:7]) - 1 + k, 12)
    return f"{y:04d}-{m + 1:02d}"
