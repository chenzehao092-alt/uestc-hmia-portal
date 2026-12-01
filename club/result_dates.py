import re
from datetime import date

from django.core.exceptions import ValidationError


# The first month is only a sorting anchor for periods without a precise date.
SEASON_START = {"寒假": 1, "春季学期": 2, "暑假": 7, "秋季学期": 9}


def result_period(value):
    """Return the display label and its chronological anchor."""
    value = re.sub(r"\s+", "", value)
    if not value:
        return "", None
    season = re.fullmatch(r"(\d{4})年(寒假|春季学期|暑假|秋季学期)", value)
    try:
        if season:
            year, name = season.groups()
            return value, date(int(year), SEASON_START[name], 1)
        # Accept a month, a date, or a range spanning two dates in the same month.
        iso = re.fullmatch(r"(\d{4})-(\d{1,2})(?:-(\d{1,2}))?", value)
        if iso:
            year, month, day = iso.groups()
            value = f"{year}年{month}月" + (f"{day}日" if day else "")
        match = re.fullmatch(r"(\d{4})年(\d{1,2})月(?:(\d{1,2})日(?:至(\d{1,2})日)?)?", value)
        if match:
            year, month, day, end = match.groups()
            start = date(int(year), int(month), int(day or 1))
            label = f"{start.year}年{start.month}月"
            if day:
                label += f"{start.day}日"
            if end:
                last = start.replace(day=int(end))
                if last < start:
                    raise ValueError
                return f"{label}至{last.day}日", last
            return label, start
    except ValueError:
        pass
    raise ValidationError("请填写有效日期、月份或学期，例如 2026年5月8日、2026年8月或2026年春季学期。")


def validate_result_period(value):
    result_period(value)
