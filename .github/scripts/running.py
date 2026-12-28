"""Render only the year and total mileage into the static GitHub Pages build."""

import http.client
import json
import math
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

HOST = "personal.connectapi.garmin.com"
TOKEN = "/personalapitoken-service/personal-api/personal-api-key/token"
ACTIVITIES = "/activitylist-service/activities/search/activities"
PAGE_SIZE = 99
METERS_PER_MILE = 1609.344
MARKER = 'id="running-mileage">I track my miles with Garmin.</p>'


def request(method, path, authorization):
    # Fixed HTTPS host, no redirects, credentials in memory only. Never log a response.
    for attempt in range(3):
        connection = http.client.HTTPSConnection(HOST, timeout=25)
        delay = 3 * (attempt + 1)
        try:
            connection.request(method, path, headers={
                "Authorization": authorization,
                "Accept": "application/json" if method == "GET" else "*/*",
            })
            response = connection.getresponse()
            if response.status == 200:
                return response.read()
            if response.status == 429:
                delay = int(response.getheader("Retry-After", "30"))
                if not 0 < delay <= 60:
                    raise SystemExit("Garmin rate limit reached. Retry later.")
            elif response.status < 500:
                raise SystemExit(f"Garmin request failed (HTTP {response.status}). Check access.")
        except (OSError, http.client.HTTPException):
            pass  # Retry transient failures without exposing private data in logs.
        finally:
            connection.close()
        if attempt < 2:
            time.sleep(delay)
    raise SystemExit("Garmin is unavailable. Leaving the previous deployment in place.")


def run_distances(first, last, fetch_page):
    """Return meters by activity ID for an inclusive interval of local run dates."""
    distances = {}
    offset = 0
    for _ in range(100):
        page = fetch_page({
            "activityType": "running", "startDate": first.isoformat(),
            "endDate": last.isoformat(), "start": offset, "limit": PAGE_SIZE,
        })
        if not isinstance(page, list):
            raise ValueError("Expected an activity list")

        previous_count = len(distances)
        for activity in page:
            kind = activity["activityType"]
            if kind["typeKey"] != "running" and kind.get("parentTypeId") != 1:
                continue
            if not first <= date.fromisoformat(activity["startTimeLocal"][:10]) <= last:
                continue
            meters = activity["distance"]
            if type(meters) not in (int, float) or not math.isfinite(meters) or meters < 0:
                raise ValueError("Invalid distance")
            activity_id = activity["activityId"]
            if type(activity_id) is not int:
                raise ValueError("Invalid activity identifier")
            if activity_id in distances and distances[activity_id] != meters:
                raise ValueError("Conflicting distances for one run")
            distances[activity_id] = meters

        if len(page) < PAGE_SIZE:
            break
        if len(distances) == previous_count:
            raise ValueError("Pagination did not advance")
        offset += len(page)
    else:
        raise ValueError("Incomplete activity list")
    return distances


def total_miles(today, fetch_page, *, verify=False):
    first = today.replace(month=1, day=1)
    distances = run_distances(first, today, fetch_page)
    if verify and first < today:
        # Re-query in smaller windows on releases to catch truncated pages.
        # Records stay in memory and never enter the site or workflow logs.
        middle = first + (today - first) // 2
        early = run_distances(first, middle, fetch_page)
        late = run_distances(middle + timedelta(days=1), today, fetch_page)
        if early.keys() & late.keys() or (early | late) != distances:
            raise SystemExit("Garmin run lists disagree. Leaving the existing site in place.")
    return math.fsum(distances.values()) / METERS_PER_MILE


def render(html, year, miles):
    if html.count(MARKER) != 1:
        raise ValueError("Missing or ambiguous mileage row")
    amount = f"{miles:,.1f}"
    unit = "mile" if amount == "1.0" else "miles"
    return html.replace(MARKER, f'id="running-mileage">{amount} {unit} so far in {year}</p>')


def main():
    key = os.environ.pop("GARMIN_PERSONAL_API_KEY", "").strip()
    if not key:
        raise SystemExit("Missing Garmin credential in the GitHub Pages environment.")
    token = request("POST", TOKEN, f"ApiKey {key}").decode().strip()
    if not token:
        raise SystemExit("Garmin did not authorize the request.")

    def fetch_page(params):
        data = request("GET", f"{ACTIVITIES}?{urlencode(params)}", f"Bearer {token}")
        return json.loads(data)

    today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
    # Keep the scheduled daily sync to one paginated pass.
    verify = os.environ.get("GITHUB_EVENT_NAME") in {"push", "workflow_dispatch"}
    miles = total_miles(today, fetch_page, verify=verify)
    if verify and today != date(today.year, 1, 1):
        print("Verified year-to-date run IDs and distances against two separate date ranges.")
    output = Path("_site/index.html")
    output.write_text(render(output.read_text(encoding="utf-8"), today.year, miles), encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Exceptions from the HTTP or JSON libraries can contain private values.
        raise SystemExit("Unable to validate Garmin mileage. No site update was published.") from None
