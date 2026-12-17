"""Pure service layer wrapping the `holidays` package.

Functions here take plain arguments and return plain dict/list structures.
No FastAPI, no HTTP. This is what the tests hit directly.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import holidays

NAME_SEPARATOR = "; "

MIN_YEAR = 1900
MAX_YEAR = 2100


class HolidayServiceError(ValueError):
    """Raised when inputs fail validation at the service layer."""


def _validate_year(year: int) -> None:
    if not (MIN_YEAR <= year <= MAX_YEAR):
        raise HolidayServiceError(
            f"year must be in [{MIN_YEAR}, {MAX_YEAR}], got {year}"
        )


def _validate_country(country: str) -> str:
    if not country or not country.strip():
        raise HolidayServiceError("country must not be empty")

    return country.strip().upper()


def _validate_subdivision(subdiv: str | None) -> str | None:
    if subdiv is None:
        return None

    value = subdiv.strip().upper()

    if not value:
        return None

    return value


def _country_holidays(
    country: str,
    years: int | list[int],
    subdiv: str | None = None,
) -> "holidays.HolidayBase":
    """Create a holiday calendar with friendly validation errors."""
    country_code = _validate_country(country)
    subdivision = _validate_subdivision(subdiv)

    try:
        kwargs: dict[str, Any] = {
            "years": years,
        }

        if subdivision:
            kwargs["subdiv"] = subdivision

        return holidays.country_holidays(
            country_code,
            **kwargs,
        )

    except (NotImplementedError, KeyError, ValueError) as exc:
        if subdivision:
            raise HolidayServiceError(
                f"unsupported country/subdivision: "
                f"{country_code!r}/{subdivision!r}"
            ) from exc

        raise HolidayServiceError(
            f"unsupported country code: {country_code!r}"
        ) from exc


def _split_names(value: str) -> list[str]:
    """Split the holidays package's '; '-joined name string."""
    if not value:
        return []

    return [
        part.strip()
        for part in value.split(NAME_SEPARATOR)
        if part.strip()
    ]


def _category_of(h: "holidays.HolidayBase") -> str:
    """Return the dominant category for a HolidayBase instance.

    The `holidays` package exposes a set of categories on each instance
    (e.g. {"public"}, {"bank"}). For the API we surface the single most
    common case, defaulting to "public".
    """
    cats = getattr(h, "categories", None)

    if not cats:
        return "public"

    if "public" in cats:
        return "public"

    return sorted(cats)[0]


def list_supported_countries() -> list[dict[str, Any]]:
    """Return all supported country codes and subdivisions."""
    raw = holidays.list_supported_countries()

    out: list[dict[str, Any]] = []

    for code in sorted(raw.keys()):
        name = code

        # The public holidays package does not expose a universal,
        # stable country-display-name registry, so use the code as
        # a reliable fallback.
        try:
            hcls = getattr(holidays, code, None)

            if hcls is not None and hasattr(hcls, "__name__"):
                name = hcls.__name__
        except Exception:
            name = code

        subdivisions = raw[code] or []

        out.append(
            {
                "code": code,
                "name": name,
                "subdivisions": list(subdivisions),
            }
        )

    return out


def countries_count() -> int:
    return len(holidays.list_supported_countries())


def get_holidays(
    country: str,
    year: int,
    subdiv: str | None = None,
) -> dict[str, Any]:
    """List all holidays for a country/subdivision-year."""
    _validate_year(year)

    country_code = _validate_country(country)
    subdivision = _validate_subdivision(subdiv)

    h = _country_holidays(
        country_code,
        years=year,
        subdiv=subdivision,
    )

    category = _category_of(h)

    rows: list[dict[str, Any]] = []

    for d in sorted(h.keys()):
        raw_name = h[d]
        names = _split_names(raw_name)

        for name in names:
            rows.append(
                {
                    "date": d.isoformat(),
                    "name": name,
                    "local_name": name,
                    "type": category,
                }
            )

    return {
        "country": country_code,
        "subdivision": subdivision,
        "year": year,
        "count": len(rows),
        "holidays": rows,
    }


def check_date(
    country: str,
    on: date,
    subdiv: str | None = None,
) -> dict[str, Any]:
    """Return whether a date is a holiday."""
    _validate_year(on.year)

    country_code = _validate_country(country)
    subdivision = _validate_subdivision(subdiv)

    h = _country_holidays(
        country_code,
        years=on.year,
        subdiv=subdivision,
    )

    value = h.get(on)

    names = _split_names(value) if value else []

    return {
        "country": country_code,
        "subdivision": subdivision,
        "date": on.isoformat(),
        "is_holiday": bool(names),
        "names": names,
    }


def next_holidays(
    country: str,
    count: int,
    after: date,
    subdiv: str | None = None,
) -> dict[str, Any]:
    """Return the next `count` holidays strictly after `after`."""
    if count < 1 or count > 50:
        raise HolidayServiceError("count must be in [1, 50]")

    _validate_year(after.year)

    country_code = _validate_country(country)
    subdivision = _validate_subdivision(subdiv)

    collected: list[dict[str, Any]] = []

    year = after.year

    while (
        len(collected) < count
        and year <= MAX_YEAR
        and year <= after.year + 5
    ):
        h = _country_holidays(
            country_code,
            years=year,
            subdiv=subdivision,
        )

        for d in sorted(h.keys()):
            if d <= after:
                continue

            names = _split_names(h[d])

            for name in names:
                collected.append(
                    {
                        "date": d.isoformat(),
                        "name": name,
                        "local_name": name,
                    }
                )

                if len(collected) >= count:
                    break

            if len(collected) >= count:
                break

        year += 1

    return {
        "country": country_code,
        "subdivision": subdivision,
        "after": after.isoformat(),
        "count": len(collected),
        "holidays": collected,
    }


def business_days(
    country: str,
    from_date: date,
    to_date: date,
    subdiv: str | None = None,
) -> dict[str, Any]:
    """Count business days in [from_date, to_date] inclusive.

    Business day:
        Monday-Friday that is not a holiday.

    Weekend holidays are included in `excluded_holidays` for visibility,
    but do not reduce `business_days` because the day was already excluded
    as a weekend.
    """
    if to_date < from_date:
        raise HolidayServiceError("'to' must be on or after 'from'")

    _validate_year(from_date.year)
    _validate_year(to_date.year)

    country_code = _validate_country(country)
    subdivision = _validate_subdivision(subdiv)

    years = list(range(from_date.year, to_date.year + 1))

    h = _country_holidays(
        country_code,
        years=years,
        subdiv=subdivision,
    )

    total = 0
    weekends = 0
    holiday_days_excluded = 0

    holiday_rows: list[dict[str, Any]] = []

    current = from_date
    one_day = timedelta(days=1)

    while current <= to_date:
        total += 1

        is_weekend = current.weekday() >= 5
        is_holiday = current in h

        if is_weekend:
            weekends += 1

            if is_holiday:
                for name in _split_names(h[current]):
                    holiday_rows.append(
                        {
                            "date": current.isoformat(),
                            "name": name,
                        }
                    )

        elif is_holiday:
            holiday_days_excluded += 1

            for name in _split_names(h[current]):
                holiday_rows.append(
                    {
                        "date": current.isoformat(),
                        "name": name,
                    }
                )

        current += one_day

    business = total - weekends - holiday_days_excluded

    return {
        "country": country_code,
        "subdivision": subdivision,
        "from": from_date.isoformat(),
        "to": to_date.isoformat(),
        "total_days": total,
        "business_days": business,
        "excluded_weekends": weekends,
        "excluded_holidays": holiday_rows,
    }