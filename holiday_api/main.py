"""FastAPI app: routes, validation, HTML landing."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

import holidays as _holidays_pkg
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse

from .logging import JsonRequestLogger
from .schema import (
    BusinessDaysResponse,
    CheckResponse,
    CountriesResponse,
    CountryInfo,
    ErrorResponse,
    HealthResponse,
    HolidaysResponse,
    NextHolidaysResponse,
)
from .service import (
    HolidayServiceError,
    business_days,
    check_date,
    countries_count,
    get_holidays,
    list_supported_countries,
    next_holidays,
)

app = FastAPI(
    title="holidays-api",
    description=(
        "FastAPI service that answers holiday questions for "
        "200+ countries and subdivisions. "
        "Powered by the `holidays` Python package."
    ),
)

app.add_middleware(JsonRequestLogger)


def _error(
    status: int,
    error: str,
    detail: str,
    field: Optional[str] = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=ErrorResponse(
            error=error,
            detail=detail,
            field=field,
        ).model_dump(),
    )


def _parse_date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HolidayServiceError(
            f"{field}: {exc}"
        ) from exc


LANDING_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>holidays-api</title>
<style>
  body {
    font-family: -apple-system, system-ui, sans-serif;
    max-width: 780px;
    margin: 2rem auto;
    padding: 0 1rem;
    color: #222;
    line-height: 1.5;
  }

  h1 {
    margin-bottom: 0.2rem;
  }

  code, pre {
    background: #f4f4f4;
    border-radius: 4px;
  }

  code {
    padding: 1px 4px;
  }

  pre {
    padding: 12px;
    overflow-x: auto;
  }

  a {
    color: #0b6;
  }

  .muted {
    color: #777;
    font-size: 0.9rem;
  }
</style>
</head>
<body>

<h1>holidays-api</h1>

<p class="muted">
  FastAPI + python-holidays.
  Country and regional holiday lookup over HTTP.
</p>

<h2>Endpoints</h2>

<ul>
  <li>
    <code>
      GET /holidays?country=CA&amp;subdiv=ON&amp;year=2026
    </code>
  </li>

  <li>
    <code>
      GET /holidays/next?country=CA&amp;subdiv=ON&amp;count=3&amp;after=2026-09-01
    </code>
  </li>

  <li>
    <code>
      GET /holidays/check?country=CA&amp;subdiv=ON&amp;date=2026-09-30
    </code>
  </li>

  <li>
    <code>
      GET /holidays/business-days?country=CA&amp;subdiv=ON&amp;from=2026-09-01&amp;to=2026-10-15
    </code>
  </li>

  <li>
    <code>GET /countries</code>
  </li>

  <li>
    <code>GET /health</code>
  </li>

  <li>
    <code>GET /docs</code>
    &mdash; OpenAPI / Swagger UI
  </li>
</ul>

<h2>Try it</h2>

<pre>curl "http://localhost:8000/holidays?country=CA&amp;subdiv=ON&amp;year=2026" | jq</pre>

</body>
</html>
"""


@app.get(
    "/",
    response_class=HTMLResponse,
    include_in_schema=False,
)
async def landing() -> HTMLResponse:
    return HTMLResponse(LANDING_HTML)


@app.get(
    "/health",
    response_model=HealthResponse,
)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        python_holidays_version=getattr(
            _holidays_pkg,
            "__version__",
            "unknown",
        ),
        countries_count=countries_count(),
    )


@app.get(
    "/holidays",
    response_model=HolidaysResponse,
    responses={422: {"model": ErrorResponse}},
)
async def holidays_get(
    country: str = Query(
        ...,
        min_length=2,
        max_length=8,
    ),
    year: int = Query(
        ...,
        ge=1900,
        le=2100,
    ),
    subdiv: Optional[str] = Query(
        None,
        min_length=2,
        max_length=8,
        description=(
            "ISO subdivision code, e.g. ON for Ontario"
        ),
    ),
):
    try:
        data = get_holidays(
            country=country,
            year=year,
            subdiv=subdiv,
        )
    except HolidayServiceError as exc:
        return _error(
            422,
            "invalid_request",
            str(exc),
        )

    return data


@app.get(
    "/holidays/next",
    response_model=NextHolidaysResponse,
    responses={422: {"model": ErrorResponse}},
)
async def holidays_next_get(
    country: str = Query(
        ...,
        min_length=2,
        max_length=8,
    ),
    count: int = Query(
        1,
        ge=1,
        le=50,
    ),
    after: Optional[str] = Query(
        None,
    ),
    subdiv: Optional[str] = Query(
        None,
        min_length=2,
        max_length=8,
        description="ISO subdivision code, e.g. ON",
    ),
):
    try:
        if after:
            anchor = _parse_date(
                after,
                "after",
            )
        else:
            anchor = datetime.now(
                timezone.utc
            ).date()

        data = next_holidays(
            country=country,
            count=count,
            after=anchor,
            subdiv=subdiv,
        )

    except HolidayServiceError as exc:
        return _error(
            422,
            "invalid_request",
            str(exc),
        )

    return data


@app.get(
    "/holidays/check",
    response_model=CheckResponse,
    responses={422: {"model": ErrorResponse}},
)
async def holidays_check_get(
    country: str = Query(
        ...,
        min_length=2,
        max_length=8,
    ),
    date_value: Optional[str] = Query(
        None,
        alias="date",
        description="ISO date; defaults to today",
    ),
    subdiv: Optional[str] = Query(
        None,
        min_length=2,
        max_length=8,
        description="ISO subdivision code, e.g. ON",
    ),
):
    try:
        if date_value:
            on = _parse_date(
                date_value,
                "date",
            )
        else:
            on = datetime.now(
                timezone.utc
            ).date()

        data = check_date(
            country=country,
            on=on,
            subdiv=subdiv,
        )

    except HolidayServiceError as exc:
        return _error(
            422,
            "invalid_request",
            str(exc),
        )

    return data


@app.get(
    "/holidays/business-days",
    response_model=BusinessDaysResponse,
    responses={422: {"model": ErrorResponse}},
    response_model_by_alias=True,
)
async def holidays_business_days_get(
    country: str = Query(
        ...,
        min_length=2,
        max_length=8,
    ),
    from_: str = Query(
        ...,
        alias="from",
    ),
    to: str = Query(
        ...,
    ),
    subdiv: Optional[str] = Query(
        None,
        min_length=2,
        max_length=8,
        description="ISO subdivision code, e.g. ON",
    ),
):
    try:
        start = _parse_date(
            from_,
            "from",
        )

        end = _parse_date(
            to,
            "to",
        )

        data = business_days(
            country=country,
            from_date=start,
            to_date=end,
            subdiv=subdiv,
        )

    except HolidayServiceError as exc:
        return _error(
            422,
            "invalid_request",
            str(exc),
        )

    return data


@app.get(
    "/countries",
    response_model=CountriesResponse,
)
async def countries_get() -> CountriesResponse:
    rows = list_supported_countries()

    return CountriesResponse(
        count=len(rows),
        countries=[
            CountryInfo(**row)
            for row in rows
        ],
    )
