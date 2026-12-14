"""
appointments.py
Pulls the report day's appointments from Radius Appointment Management and
summarizes no-shows and late cancellations for the top of the Daily Summary.

Reads the grid's Kendo dataSource as JSON instead of using Export to Excel
(same approach as ~/mathnasium-heatmap/radius_appointments.py). One day is
far below the endpoint's 500-row cap.

Radius SessionStatus values seen: Attended, Drop-In, Cancelled,
Late cancelled, No show, "No-show, exception made".
"""

import os
from datetime import date, datetime
from playwright.sync_api import sync_playwright

RADIUS_LOGIN_URL = "https://radius.mathnasium.com/Account/Login"
RADIUS_APPT_URL  = "https://radius.mathnasium.com/AppointmentManagement"

NO_SHOW_STATUSES     = {"no show", "no-show, exception made"}
LATE_CANCEL_STATUSES = {"late cancelled"}
CANCEL_STATUSES      = {"cancelled"}


def fetch_appointments(report_date: date) -> list[dict]:
    """Return every appointment (both centers) on report_date as raw Radius rows."""
    username = os.environ.get("RADIUS_USERNAME")
    password = os.environ.get("RADIUS_PASSWORD")
    day = f"{report_date.month}/{report_date.day}/{report_date.year}"

    with sync_playwright() as p:
        with p.chromium.launch(headless=True) as browser:
            with browser.new_context() as context:
                page = context.new_page()
                print("[appointments] Logging into Radius ...")
                page.goto(RADIUS_LOGIN_URL, wait_until="domcontentloaded")
                page.wait_for_selector("#UserName")
                page.fill("#UserName", username)
                page.fill("#Password", password)
                page.click("#login")
                # Radius pages often never reach "networkidle" — wait for concrete signals.
                page.wait_for_url(lambda u: "/Account/Login" not in u, timeout=60000)

                print(f"[appointments] Loading appointments for {day} ...")
                page.goto(RADIUS_APPT_URL, wait_until="domcontentloaded")
                page.wait_for_function(
                    "window.jQuery && jQuery('#appointmentsGrid').data('kendoGrid')"
                    " && jQuery('#startDateSelect').data('kendoDatePicker')",
                    timeout=60000)
                page.evaluate("$('#appointmentsGrid').data('kendoGrid').dataSource.pageSize(2000);")
                result = page.evaluate(f"""
                    (async function() {{
                        var s = $('#startDateSelect').data('kendoDatePicker');
                        var e = $('#endDateSelect').data('kendoDatePicker');
                        s.value('{day}'); s.trigger('change');
                        e.value('{day}'); e.trigger('change');
                        var grid = $('#appointmentsGrid').data('kendoGrid');
                        await grid.dataSource.read();
                        return {{ total: grid.dataSource.total(),
                                  rows: grid.dataSource.data().toJSON() }};
                    }})();
                """)

    rows = result["rows"]
    print(f"[appointments] {len(rows)} appointments (server total {result['total']})")
    if result["total"] != len(rows):
        raise RuntimeError(f"Only got {len(rows)} of {result['total']} appointments")
    return rows


def _time_key(t: str) -> int:
    try:
        return int(datetime.strptime(t.strip(), "%I:%M %p").strftime("%H%M"))
    except (ValueError, AttributeError):
        return 9999


def summarize_absences(rows: list[dict], center: str, report_date: date,
                       dwp_names: set[str] = frozenset()) -> dict:
    """
    No-shows and late cancels for one center on one day, sorted by time.
    Regular cancellations are only counted. A no-show whose name also appears
    in the DWP report is marked: they probably came and the status is wrong.
    """
    day = f"{report_date.month}/{report_date.day}/{report_date.year}"
    dwp_lower = {n.strip().lower() for n in dwp_names}

    no_shows, late_cancels, cancelled = [], [], 0
    for r in rows:
        if (r.get("Center") or "").strip() != center:
            continue
        if (r.get("AppointmentDateString") or "").strip() != day:
            continue
        status = (r.get("SessionStatus") or "").strip().lower()
        name = (r.get("StudentName") or "").strip()
        item = {
            "name":      name,
            "account":   (r.get("AccountName") or "").strip(),
            "time":      (r.get("AppointmentTimeString") or "").strip(),
            "exception": status == "no-show, exception made",
            "in_dwp":    name.lower() in dwp_lower,
        }
        if status in NO_SHOW_STATUSES:
            no_shows.append(item)
        elif status in LATE_CANCEL_STATUSES:
            late_cancels.append(item)
        elif status in CANCEL_STATUSES:
            cancelled += 1

    no_shows.sort(key=lambda x: _time_key(x["time"]))
    late_cancels.sort(key=lambda x: _time_key(x["time"]))
    return {"no_shows": no_shows, "late_cancels": late_cancels, "cancelled_count": cancelled}
