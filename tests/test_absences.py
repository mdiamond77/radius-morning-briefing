from datetime import date
from appointments import summarize_absences

D = date(2026, 12, 10)
def r(name, status, time="4:00 PM", center="Teaneck", day="12/10/2026"):
    return {"StudentName": name, "SessionStatus": status, "AppointmentTimeString": time,
            "Center": center, "AppointmentDateString": day, "AccountName": "Parent"}

def test_classifies_and_sorts():
    rows = [r("B", "No show", "5:00 PM"), r("A", "No show", "3:30 PM"),
            r("C", "Late cancelled"), r("D", "Cancelled"), r("E", "Cancelled"),
            r("F", "Attended"), r("G", "No-show, exception made"),
            r("H", "No show", center="Englewood"), r("I", "No show", day="12/9/2026")]
    out = summarize_absences(rows, "Teaneck", D, {"B"})
    assert [a["name"] for a in out["no_shows"]] == ["A", "G", "B"]
    assert out["no_shows"][2]["in_dwp"] and out["no_shows"][1]["exception"]
    assert [a["name"] for a in out["late_cancels"]] == ["C"]
    assert out["cancelled_count"] == 2
