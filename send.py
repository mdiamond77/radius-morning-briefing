"""
send.py
Renders the Daily Summary HTML email and sends it via SMTP.
"""

import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import date

# ─── CONFIGURATION ────────────────────────────────────────────────────────────
SMTP_HOST     = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT     = int(os.environ.get("SMTP_PORT", "465"))
SMTP_USER     = os.environ["SMTP_USER"]
SMTP_PASSWORD = os.environ["SMTP_PASSWORD"]
RECIPIENTS    = os.environ["REPORT_RECIPIENTS"]
CENTER_NAME   = os.environ.get("CENTER_NAME", "Teaneck")

# Logo embedded as base64 PNG (white, transparent bg) — always displays in Gmail
LOGO_URL = "https://raw.githubusercontent.com/mdmathnasiums/radius-morning-briefing/main/static/logo.png"
# ──────────────────────────────────────────────────────────────────────────────


def ratio_cell_colors(students: int, instructors: int) -> tuple:
    """(background, text) for a ratio cell, using the same tiers as the tutoring heatmap."""
    if students == 0:
        return "#f0f0f0", "#1a1a1a"
    if instructors == 0:
        return "#d1d5db", "#1a1a1a"
    ratio = students / instructors
    if ratio < 2.25:
        return "#86efac", "#1a1a1a"
    if ratio < 2.75:
        return "#fde047", "#1a1a1a"
    if ratio <= 3.0:
        return "#fca5a5", "#1a1a1a"
    return "#ef4444", "#ffffff"


def _enrollment_section(e: dict) -> str:
    """Render the enrollment section HTML."""
    if not e:
        return '<div style="border:2px dashed #d0d0d0;border-radius:6px;padding:20px;text-align:center;color:#999;font-style:italic;font-size:13px;">Enrollment data unavailable.</div>'

    def fmt_date(d):
        if hasattr(d, "strftime"): return d.strftime("%-m/%-d")
        return str(d)

    def enroll_table(enrollments):
        if not enrollments:
            return '<p style="font-size:13px;font-style:italic;color:#999;margin:4px 0 10px;">None recorded.</p>'
        rows = ""
        for en in enrollments:
            typ = en.get("classification", "")
            color = "#1d4ed8" if typ == "new" else "#6d28d9"
            bg    = "#eff6ff" if typ == "new" else "#f5f3ff"
            label = "New" if typ == "new" else "Re-enroll"
            pill  = f'<span style="display:inline-block;font-size:10px;font-weight:700;background:{bg};color:{color};border-radius:3px;padding:1px 6px;margin-right:4px;">{label}</span>'
            rows += f'<tr><td style="padding:7px 8px;border-bottom:1px solid #f5f5f5;font-size:13px;font-weight:700;">{en["name"]}</td><td style="padding:7px 8px;border-bottom:1px solid #f5f5f5;font-size:13px;">{pill}</td><td style="padding:7px 8px;border-bottom:1px solid #f5f5f5;font-size:12px;color:#666;">{fmt_date(en["start"])}</td><td style="padding:7px 8px;border-bottom:1px solid #f5f5f5;font-size:12px;color:#666;">Gr.&nbsp;{en.get("grade","")}</td></tr>'
        return f'<table width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:10px;"><thead><tr style="background:#fafafa;"><th style="text-align:left;padding:6px 8px;font-size:11px;color:#888;border-bottom:2px solid #e0e0e0;text-transform:uppercase;letter-spacing:0.3px;">Student</th><th style="text-align:left;padding:6px 8px;font-size:11px;color:#888;border-bottom:2px solid #e0e0e0;text-transform:uppercase;letter-spacing:0.3px;">Type</th><th style="text-align:left;padding:6px 8px;font-size:11px;color:#888;border-bottom:2px solid #e0e0e0;text-transform:uppercase;letter-spacing:0.3px;">Start</th><th style="text-align:left;padding:6px 8px;font-size:11px;color:#888;border-bottom:2px solid #e0e0e0;text-transform:uppercase;letter-spacing:0.3px;">Grade</th></tr></thead><tbody>{rows}</tbody></table>'

    def type_block(title, color, this_m, last_m, this_w, m_label, lm_label, w_label, show_detail=True):
        """Render one enrollment type block. Detail only shown for current month/week."""
        if not this_m and not last_m and not this_w:
            return ""
        html  = f'<div style="margin-bottom:18px;">'
        html += f'<div style="font-size:13px;font-weight:500;color:{color};margin:14px 0 8px;padding-bottom:4px;border-bottom:2px solid {color};">{title}</div>'
        # Mini stat row — week / this month / last month
        html += '<table width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:12px;"><tr>'
        for label, count in [(w_label, len(this_w)), (m_label, len(this_m)), (lm_label, len(last_m))]:
            html += f'<td style="padding:0 6px 0 0;"><div style="border:1px solid #e0e0e0;border-radius:6px;padding:10px 8px;text-align:center;"><div style="font-size:11px;color:#666;margin-bottom:4px;">{label}</div><div style="font-size:22px;font-weight:700;color:#1a1a1a;">{count}</div></div></td>'
        html += '</tr></table>'
        if show_detail:
            # This month detail only — week count shown in stat row above
            if this_m:
                html += f'<p style="font-size:12px;font-weight:700;color:#555;margin:8px 0 4px;">{m_label}</p>{enroll_table(this_m)}'
        html += '</div>'
        return html

    roster      = e.get("active_roster", "—")
    enrolled    = e.get("enrolled_count", "—")
    on_hold     = e.get("on_hold_count", "—")
    m_label     = e.get("month_label", "This month")
    lm_label    = e.get("last_month_label", "Last month")
    w_label     = e.get("week_label", "This week")
    report_date = e.get("report_date")

    this_m_all = e.get("this_month", [])
    last_m_all = e.get("last_month", [])
    this_w_all = e.get("this_week", [])

    # ── Top stat row ───────────────────────────────────────────────────────────
    def stat_td(label, val, sub=None):
        sub_html = f'<div style="font-size:10px;color:#999;margin-top:2px;">{sub}</div>' if sub else ""
        return f'<td style="padding:0 6px 0 0;"><div style="border:1px solid #e0e0e0;border-radius:6px;padding:14px 10px;text-align:center;"><div style="font-size:12px;color:#666;margin-bottom:6px;">{label}</div><div style="font-size:28px;font-weight:700;color:#1a1a1a;">{val}</div>{sub_html}</div></td>'

    stat_row = '<table width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:20px;"><tr>'
    on_hold_sub = f"plus {on_hold} on hold" if on_hold and on_hold != "—" and int(on_hold) > 0 else ""
    stat_row += stat_td("Active Roster", enrolled, on_hold_sub)
    stat_row += stat_td(f"New {m_label}", len(e.get("this_month_standard", [])))
    stat_row += stat_td(f"New {lm_label}", len(e.get("last_month_standard", [])))
    stat_row += stat_td(f"New {w_label}", len(e.get("this_week_standard", [])))
    stat_row += '</tr></table>'

    # ── Standard enrollments ───────────────────────────────────────────────────
    standard = type_block("Standard Enrollments", "#c8271e",
        e.get("this_month_standard", []), e.get("last_month_standard", []),
        e.get("this_week_standard", []), m_label, lm_label, w_label)

    # ── Private — only show if there are any TODAY ─────────────────────────────
    private_today = [en for en in e.get("this_week_private", [])
                     if report_date and hasattr(en.get("start"), "isoformat")
                     and en["start"] == report_date] if report_date else []
    private_today_all = [en for en in e.get("this_month_private", [])
                         if report_date and hasattr(en.get("start"), "isoformat")
                         and en["start"] == report_date] if report_date else []

    private = ""
    if private_today_all or e.get("this_month_private") or e.get("last_month_private"):
        # Show full block but only if there's data; detail only for today
        private = type_block("Private Enrollments", "#1d4ed8",
            e.get("this_month_private", []), e.get("last_month_private", []),
            e.get("this_week_private", []), m_label, lm_label, w_label)

    # ── Summer — only show if there are any ───────────────────────────────────
    summer = type_block("Summer Enrollments", "#d97706",
        e.get("this_month_summer", []), e.get("last_month_summer", []),
        e.get("this_week_summer", []), m_label, lm_label, w_label)

    # ── Plan changes — only show if any TODAY ─────────────────────────────────
    plans = e.get("plan_changes_this_month", [])
    plans_today = [p for p in plans
                   if report_date and hasattr(p.get("start"), "isoformat")
                   and p["start"] == report_date] if report_date else []

    plan_section = ""
    if plans_today:
        plan_rows = "".join(
            f'<tr><td style="padding:6px 8px;border-bottom:1px solid #f5f5f5;font-size:13px;">{p["name"]}</td>'
            f'<td style="padding:6px 8px;border-bottom:1px solid #f5f5f5;font-size:12px;color:#666;">{fmt_date(p["start"])}</td>'
            f'<td style="padding:6px 8px;border-bottom:1px solid #f5f5f5;font-size:12px;color:#666;">{p.get("type","")}</td></tr>'
            for p in plans_today
        )
        plan_section = f"""
        <div style="margin-bottom:18px;">
          <div style="font-size:13px;font-weight:500;color:#6b7280;margin:14px 0 8px;padding-bottom:4px;border-bottom:2px solid #e0e0e0;">Plan Changes Today (not counted)</div>
          <table width="100%" cellpadding="0" cellspacing="0" style="opacity:0.8;">
            <thead><tr style="background:#fafafa;">
              <th style="text-align:left;padding:6px 8px;font-size:11px;color:#888;border-bottom:2px solid #e0e0e0;text-transform:uppercase;letter-spacing:0.3px;">Student</th>
              <th style="text-align:left;padding:6px 8px;font-size:11px;color:#888;border-bottom:2px solid #e0e0e0;text-transform:uppercase;letter-spacing:0.3px;">Date</th>
              <th style="text-align:left;padding:6px 8px;font-size:11px;color:#888;border-bottom:2px solid #e0e0e0;text-transform:uppercase;letter-spacing:0.3px;">Plan</th>
            </tr></thead>
            <tbody>{plan_rows}</tbody>
          </table>
        </div>"""

    return stat_row + standard + private + summer + plan_section


def _history_block(history: list[dict]) -> str:
    """Render the 7-day avg pages trend as stat boxes at the top of the Instructors section."""
    if not history:
        return ""
    max_pages = max((e["avg_pages"] for e in history), default=1) or 1
    cells = ""
    for e in history:
        pct        = round(e["avg_pages"] / max_pages * 100)
        date_label = e["date"][5:]  # MM-DD
        score_str  = f"{e['avg_score']}/3" if e["avg_score"] else "—"
        cells += f"""<td style="padding:0 6px 0 0;">
          <div style="border:1px solid #e0e0e0;border-radius:6px;padding:10px 8px;text-align:center;">
            <div style="font-size:11px;color:#888;margin-bottom:6px;font-weight:600;letter-spacing:0.3px;">{date_label}</div>
            <div style="font-size:22px;font-weight:700;color:#1a1a1a;line-height:1;">{e['avg_pages']}</div>
            <div style="font-size:10px;color:#aaa;margin-bottom:8px;">avg pages</div>
            <div style="background:#f0f0f0;border-radius:3px;height:6px;overflow:hidden;margin-bottom:6px;">
              <div style="background:#c8271e;opacity:0.55;height:100%;width:{pct}%;border-radius:3px;"></div>
            </div>
            <div style="font-size:10px;color:#888;">{e['sessions']} sessions</div>
            <div style="font-size:10px;color:#888;">{score_str}</div>
          </div>
        </td>"""
    return f"""
    <div style="margin-bottom:20px;">
      <p style="font-size:13px;font-weight:700;color:#1a1a1a;margin:0 0 8px;">7-day avg pages per session</p>
      <table width="100%" cellpadding="0" cellspacing="0"><tr>{cells}</tr></table>
    </div>"""


def _absences_section(absences) -> str:
    """No-shows / late cancels box. absences=None means the Radius pull failed."""
    if absences is None:
        return ('<p style="font-size:13px;color:#b45309;margin:4px 0;">&#9888; Couldn&rsquo;t load '
                'appointments from Radius tonight &mdash; check Appointment Management directly.</p>')

    def rows(items, label_color):
        out = ""
        for a in items:
            tags = ""
            if a.get("exception"):
                tags += ' <span style="background:#f3f4f6;color:#555;border-radius:3px;padding:1px 6px;font-size:10px;">exception made</span>'
            if a.get("in_dwp"):
                tags += ' <span style="background:#fef3c7;color:#92400e;border-radius:3px;padding:1px 6px;font-size:10px;">has a DWP session &mdash; check status</span>'
            account = f'<span style="color:#999;font-size:11px;"> &middot; {a["account"]}</span>' if a.get("account") else ""
            out += (f'<tr><td style="padding:5px 8px;font-size:13px;color:#555;white-space:nowrap;width:70px;">{a["time"]}</td>'
                    f'<td style="padding:5px 8px;font-size:13px;color:{label_color};"><b>{a["name"]}</b>{account}{tags}</td></tr>')
        return f'<table width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:10px;">{out}</table>'

    ns, lc, cc = absences["no_shows"], absences["late_cancels"], absences["cancelled_count"]
    html = ""
    html += f'<p style="font-size:13px;font-weight:700;color:#c8271e;margin:4px 0 6px;">No-shows ({len(ns)})</p>'
    html += rows(ns, "#1a1a1a") if ns else '<p style="font-size:13px;font-style:italic;color:#166534;margin:0 0 10px;">&#10003; None</p>'
    html += f'<p style="font-size:13px;font-weight:700;color:#b45309;margin:4px 0 6px;">Late cancels ({len(lc)})</p>'
    html += rows(lc, "#1a1a1a") if lc else '<p style="font-size:13px;font-style:italic;color:#166534;margin:0 0 10px;">&#10003; None</p>'
    html += f'<p style="font-size:12px;color:#777;margin:8px 0 0;">Plus {cc} regular cancellation{"" if cc == 1 else "s"} (not listed).</p>'
    return html


def render_email(data: dict, ai: dict, enrollment_data: dict = None,
                 history: list[dict] = None, absences=None) -> str:
    enrollment_data = enrollment_data or {}
    history_block   = _history_block(history or [])

    # ── Helpers ───────────────────────────────────────────────────────────────
    def stat_box(label, value, sub=None):
        sub_html = f'<div style="font-size:10px;color:#999;margin-top:3px;">{sub}</div>' if sub else ""
        return f"""
        <td style="padding:0 6px 0 0;">
          <div style="border:1px solid #e0e0e0;border-radius:6px;padding:14px 10px;text-align:center;">
            <div style="font-size:12px;color:#666;margin-bottom:6px;">{label}</div>
            <div style="font-size:28px;font-weight:700;color:#1a1a1a;line-height:1;">{value}</div>
            {sub_html}
          </div>
        </td>"""

    private_count = data.get("private_sessions", 0)
    private_note  = f"inc. {private_count} private" if private_count else None

    def section(title, subtitle=""):
        sub = f'<div style="font-size:12px;color:#777;font-style:italic;margin-top:3px;">{subtitle}</div>' if subtitle else ""
        return f"""
        <div style="border:1px solid #e8e8e8;border-left:4px solid #c8271e;border-radius:0 8px 8px 0;margin-bottom:20px;overflow:hidden;">
          <div style="padding:13px 20px 10px;background:#fafafa;border-bottom:1px solid #f0f0f0;">
            <div style="font-size:15px;font-weight:700;color:#1a1a1a;">{title}</div>{sub}
          </div>
          <div style="padding:16px 20px;">"""

    def section_end():
        return "</div></div>"

    def ok(msg):
        return f'<p style="font-size:13px;font-style:italic;color:#166534;margin:4px 0;">&#10003; {msg}</p>'

    def subh(text, color="#1a1a1a", mt=14):
        return f'<p style="font-size:13px;font-weight:700;color:{color};margin:{mt}px 0 8px;">{text}</p>'

    # ── Attendance rows ────────────────────────────────────────────────────────
    att_rows = ""
    max_s = max((b["count"] for b in data["att_buckets"]), default=1)
    for b in data["att_buckets"]:
        pct   = round(b["count"] / max_s * 100)
        ratio = b.get("ratio")
        ratio_str = f"{ratio}:1" if ratio else "—"
        ratio_bg, ratio_fg = ratio_cell_colors(b["count"], b.get("instructors") or 0)

        peak_tag = ' <span style="background:#c8271e;color:#fff;border-radius:3px;padding:1px 6px;font-size:10px;font-weight:700;">Peak</span>' if b["peak"] else ""
        bar_opacity = "1.0" if b["peak"] else "0.35"

        att_rows += f"""
        <tr>
          <td style="padding:8px 8px 2px;font-size:13px;color:#555;white-space:nowrap;">
            {b['label']}{peak_tag}
          </td>
          <td style="padding:8px 8px 2px;width:120px;">
            <div style="background:#f0f0f0;border-radius:3px;height:12px;overflow:hidden;">
              <div style="background:#c8271e;opacity:{bar_opacity};height:100%;width:{pct}%;border-radius:3px;"></div>
            </div>
          </td>
          <td style="padding:8px 8px 2px;font-size:13px;font-weight:700;text-align:center;">{b['count']}</td>
          <td style="padding:8px 8px 2px;font-size:13px;font-weight:700;text-align:center;">{b.get('instructors', '—')}</td>
          <td style="padding:8px 8px 2px;font-size:13px;font-weight:700;text-align:center;background:{ratio_bg};color:{ratio_fg};">{ratio_str}</td>
        </tr>
        <tr>
          <td colspan="5" style="padding:0 8px 8px 8px;font-size:11px;color:#999;border-bottom:1px solid #f5f5f5;">
            {', '.join(b['students'])}
          </td>
        </tr>"""

    # ── Below 3.0 Mathlete score ───────────────────────────────────────────────
    below_mathlete = [
        s for s in data["sessions"]
        if s["score"] is not None and s["score"] < 3.0
    ]
    if below_mathlete:
        def _instructor_tag(inst):
            if not inst:
                return ""
            return f'<span style="font-size:11px;font-weight:400;color:#888;margin-left:6px;">({inst})</span>'

        below_rows = "".join(
            f'<tr>'
            f'<td style="padding:8px;border-bottom:1px solid #f0f0f0;font-weight:700;font-size:13px;">'
            f'{s["name"]}{_instructor_tag(s["instructor"])}'
            f'</td>'
            f'<td style="padding:8px;border-bottom:1px solid #f0f0f0;font-size:13px;">'
            f'<span style="display:inline-block;background:#fef9c3;color:#713f12;border:1px solid #fde047;border-radius:3px;padding:1px 6px;font-size:11px;font-weight:600;">{s["score"]}/3</span>'
            f'</td>'
            f'</tr>'
            for s in sorted(below_mathlete, key=lambda x: x["score"])
        )
        below_mathlete_html = f"""
        {subh("Below 3.0 Mathlete score", color="#854F0B")}
        <table width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:16px;">
          <thead><tr style="background:#fafafa;">
            <th style="text-align:left;padding:6px 8px;font-size:12px;color:#555;border-bottom:2px solid #e0e0e0;">Student</th>
            <th style="text-align:left;padding:6px 8px;font-size:12px;color:#555;border-bottom:2px solid #e0e0e0;">Score</th>
          </tr></thead>
          <tbody>{below_rows}</tbody>
        </table>"""
    else:
        below_mathlete_html = ""

    # ── Assessment section ─────────────────────────────────────────────────────
    def assessment_cell(names):
        if not names:
            return '<span style="font-size:12px;font-style:italic;color:#999;">None today</span>'
        return "".join(
            f'<div style="font-size:13px;padding:2px 0;color:#1a1a1a;">{n}</div>'
            for n in names
        )

    assessments = data.get("assessments", {})
    any_assessments = any(assessments.get(k) for k in assessments)
    if any_assessments:
        assessment_html = f"""
        <table width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e8e8e8;border-radius:8px;border-collapse:separate;border-spacing:0;overflow:hidden;">
          <thead>
            <tr style="background:#fafafa;">
              <th style="width:130px;padding:8px 12px;text-align:left;font-size:11px;font-weight:600;color:#888;text-transform:uppercase;letter-spacing:0.3px;border-bottom:1px solid #e8e8e8;border-right:1px solid #e8e8e8;"></th>
              <th style="padding:8px 12px;text-align:left;font-size:11px;font-weight:600;color:#888;text-transform:uppercase;letter-spacing:0.3px;border-bottom:1px solid #e8e8e8;border-right:1px solid #e8e8e8;">In progress</th>
              <th style="padding:8px 12px;text-align:left;font-size:11px;font-weight:600;color:#888;text-transform:uppercase;letter-spacing:0.3px;border-bottom:1px solid #e8e8e8;">Completed</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td style="padding:10px 12px;font-size:12px;font-weight:600;color:#1a1a1a;background:#fafafa;border-right:1px solid #e8e8e8;border-bottom:1px solid #e8e8e8;vertical-align:top;">Pre</td>
              <td style="padding:10px 12px;border-right:1px solid #e8e8e8;border-bottom:1px solid #e8e8e8;vertical-align:top;">{assessment_cell(assessments.get("pre_in_progress", []))}</td>
              <td style="padding:10px 12px;border-bottom:1px solid #e8e8e8;vertical-align:top;">{assessment_cell(assessments.get("pre_completed", []))}</td>
            </tr>
            <tr>
              <td style="padding:10px 12px;font-size:12px;font-weight:600;color:#1a1a1a;background:#fafafa;border-right:1px solid #e8e8e8;border-bottom:1px solid #e8e8e8;vertical-align:top;">Post</td>
              <td style="padding:10px 12px;border-right:1px solid #e8e8e8;border-bottom:1px solid #e8e8e8;vertical-align:top;">{assessment_cell(assessments.get("post_in_progress", []))}</td>
              <td style="padding:10px 12px;border-bottom:1px solid #e8e8e8;vertical-align:top;">{assessment_cell(assessments.get("post_completed", []))}</td>
            </tr>
            <tr>
              <td style="padding:10px 12px;font-size:12px;font-weight:600;color:#1a1a1a;background:#fafafa;border-right:1px solid #e8e8e8;vertical-align:top;">Progress Check</td>
              <td style="padding:10px 12px;border-right:1px solid #e8e8e8;vertical-align:top;">{assessment_cell(assessments.get("progress_in_progress", []))}</td>
              <td style="padding:10px 12px;vertical-align:top;">{assessment_cell(assessments.get("progress_completed", []))}</td>
            </tr>
          </tbody>
        </table>"""
        assessment_section = f"""
      {subh("Assessments")}
      {assessment_html}"""
    else:
        assessment_section = ""
    mastery_rows = ""
    for m in data["mastery_list"]:
        topics_html = "".join(
            f'<div style="margin:2px 0;"><span style="display:inline-block;background:#f0fdf4;color:#166534;border:1px solid #bbf7d0;border-radius:3px;padding:1px 6px;font-size:11px;font-weight:600;margin-right:4px;">&#10003; Mastered</span>{t}</div>'
            for t in m["topics"]
        )
        mastery_rows += f"""
        <tr>
          <td style="padding:10px 8px;border-bottom:1px solid #f0f0f0;font-weight:700;font-size:13px;vertical-align:top;white-space:nowrap;">{m['name']}</td>
          <td style="padding:10px 8px;border-bottom:1px solid #f0f0f0;font-size:13px;">{topics_html}</td>
        </tr>"""

    # ── Standout sessions ──────────────────────────────────────────────────────
    standouts_html = ""
    for s in ai.get("standouts", []):
        quote_html = f'<div style="font-style:italic;color:#666;font-size:12px;margin-top:6px;padding-left:12px;border-left:3px solid #e0e0e0;">&ldquo;{s["quote"]}&rdquo;</div>' if s.get("quote") else ""
        standouts_html += f"""
        <div style="padding:12px 0;border-bottom:1px solid #f0f0f0;">
          <div style="font-weight:700;font-size:14px;">{s['name']}</div>
          <div style="font-size:13px;color:#444;margin-top:3px;">{s['highlight']}</div>
          {quote_html}
        </div>"""
    if not standouts_html:
        standouts_html = ok("No standout sessions identified.")

    # ── Internal notes ─────────────────────────────────────────────────────────
    internal_html = ""
    for n in data["internal_notes"]:
        # Show first instructor name only (may be comma-separated if team-taught)
        instructor = (n.get("instructor") or "").split(",")[0].strip()
        instructor_html = f'<span style="font-size:11px;color:#888;font-style:italic;margin-left:6px;">— {instructor}</span>' if instructor else ""
        internal_html += f"""
        <div style="padding:8px 0;border-bottom:1px solid #f0f0f0;">
          <div style="font-weight:700;font-size:13px;">{n['name']}{instructor_html}</div>
          <div style="font-size:13px;color:#444;margin-top:2px;">{n['note']}</div>
        </div>"""
    if not internal_html:
        internal_html = ok("No internal notes today &mdash; all systems ran smoothly!")

    # ── Instructor rows ────────────────────────────────────────────────────────
    LOW_PAGES_THRESHOLD = 4  # a session below this many pages is flagged red

    def student_pages_html(students):
        parts = []
        for st in students:
            if isinstance(st, dict):
                low = st["pages"] < LOW_PAGES_THRESHOLD
                style = "color:#c8271e;font-weight:700;" if low else ""
                parts.append(f'<span style="{style}">{st["name"]} ({st["pages"]})</span>')
            else:
                parts.append(str(st))
        return ", ".join(parts)

    instructor_rows = ""
    for i in data["instructor_summary"]:
        cd = i.get("is_center_director", False)
        name_html = f'{i["name"]} <span style="font-size:11px;font-weight:400;color:#888;font-style:italic;">(excluded from ratios)</span>' if cd else i["name"]
        avg_pages_html = f"{i['avg_pages']:.1f}" if i.get("avg_pages") is not None else "&mdash;"
        instructor_rows += f"""
        <tr style="{'opacity:0.7;' if cd else ''}">
          <td style="padding:8px;border-bottom:1px solid #f0f0f0;font-weight:700;font-size:13px;">{name_html}</td>
          <td style="padding:8px;border-bottom:1px solid #f0f0f0;font-size:13px;">{i['count']}</td>
          <td style="padding:8px;border-bottom:1px solid #f0f0f0;font-size:13px;">{avg_pages_html}</td>
          <td style="padding:8px;border-bottom:1px solid #f0f0f0;font-size:12px;color:#666;">{student_pages_html(i['students'])}</td>
        </tr>"""

    # ── Behavioral concerns (shown under Internal Notes only if present) ─────────
    quality = ai.get("quality", {"academic": [], "behavioral": [], "qc": []})
    behavioral = quality.get("behavioral", [])
    if behavioral:
        rows = "".join(
            f'<div style="padding:8px 0;border-bottom:1px solid #f0f0f0;">'
            f'<div style="font-weight:700;font-size:13px;">{item["name"]}</div>'
            f'<div style="font-size:12px;color:#555;margin-top:2px;">{item["reason"]}</div>'
            f'</div>'
            for item in behavioral
        )
        behavioral_html = f"""
        <div style="margin-top:16px;border-top:2px solid #fee2e2;padding-top:12px;">
          <div style="font-size:12px;font-weight:700;color:#dc2626;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:8px;">&#9888; Behavioral Concerns</div>
          <p style="font-size:12px;color:#888;font-style:italic;margin:0 0 8px;">&#9679; AI-generated</p>
          {rows}
        </div>"""
    else:
        behavioral_html = ""

    # ── Full HTML ──────────────────────────────────────────────────────────────
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>Daily Summary &mdash; {data['center']} &mdash; {data['report_date']}</title>
</head>
<body style="margin:0;padding:0;background:#f4f4f0;font-family:Arial,sans-serif;">
<div style="max-width:700px;margin:0 auto;background:#fff;">

  <!-- HEADER — white logo area + red title bar -->
  <div style="background:#000;padding:16px 28px 12px;">
    <img src="{LOGO_URL}" alt="Mathnasium" width="100%" style="display:block;">
  </div>
  <div style="background:#c8271e;padding:12px 28px;display:flex;align-items:center;justify-content:space-between;">
    <div style="color:#fff;font-size:18px;font-weight:600;letter-spacing:0.2px;">Daily Summary Report &mdash; {data['center']}</div>
    <div style="color:#fff;font-size:12px;opacity:0.85;">{data['report_date']}</div>
  </div>

  <div style="padding:24px 28px;">

    <!-- NO-SHOWS / CANCELS -->
    {section("No-Shows &amp; Late Cancels", "From Radius Appointment Management")}
      {_absences_section(absences)}
    {section_end()}

    <!-- INTERNAL NOTES -->
    {section("Internal Notes", "Instructor-flagged items for the Center Director")}
      {internal_html}
      {behavioral_html}
    {section_end()}

    <!-- DAILY SUMMARY (AI) -->
    {section("Daily Summary", "AI-generated overview of today&rsquo;s sessions")}
      <p style="font-size:13px;color:#555;margin-bottom:10px;font-style:italic;">&#9679; AI-generated</p>
      <div style="background:#fafafa;border-radius:6px;padding:14px 18px;">
        {"".join(
            f'<div style="display:flex;gap:10px;padding:4px 0;font-size:14px;line-height:1.6;color:#333;"><span style="color:#c8271e;font-weight:700;flex-shrink:0;">–</span><span>{line.lstrip("-–—").strip()}</span></div>'
            for line in ai.get("executive_summary", "Summary unavailable.").split("\n")
            if line.strip() and line.strip() not in ("-", "–", "—")
        )}
      </div>
    {section_end()}

    <!-- ENROLLMENTS -->
    {section("Enrollments", "New and re-enrollments only &mdash; plan changes excluded")}
      {_enrollment_section(enrollment_data)}
    {section_end()}

    <!-- ATTENDANCE -->
    {section("Attendance", "Half-hour occupancy with student-to-instructor ratio")}
      {subh("Session overview")}
      <table width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:16px;">
        <tr>
          {stat_box("Total Sessions", data['total_sessions'], private_note)}
          {stat_box("Unique Students", data['unique_students'])}
        </tr>
      </table>
      {subh("By half-hour")}
      <table width="100%" cellpadding="0" cellspacing="0">
        <thead>
          <tr style="background:#fafafa;">
            <th style="text-align:left;padding:6px 8px;font-size:11px;color:#888;border-bottom:2px solid #e0e0e0;text-transform:uppercase;letter-spacing:0.4px;">Time</th>
            <th style="padding:6px 8px;font-size:11px;color:#888;border-bottom:2px solid #e0e0e0;width:120px;"></th>
            <th style="text-align:center;padding:6px 8px;font-size:11px;color:#888;border-bottom:2px solid #e0e0e0;text-transform:uppercase;letter-spacing:0.4px;">Students</th>
            <th style="text-align:center;padding:6px 8px;font-size:11px;color:#888;border-bottom:2px solid #e0e0e0;text-transform:uppercase;letter-spacing:0.4px;">Instructors</th>
            <th style="text-align:center;padding:6px 8px;font-size:11px;color:#888;border-bottom:2px solid #e0e0e0;text-transform:uppercase;letter-spacing:0.4px;">Ratio</th>
          </tr>
        </thead>
        <tbody>{att_rows}</tbody>
      </table>
    {section_end()}

    <!-- ACADEMIC ACCOMPLISHMENTS -->
    {section("Academic Accomplishments", "Mastery checks trigger a celebratory parent text &mdash; ensure all are documented in DWP")}
      {subh("Today&rsquo;s learning metrics")}
      <table width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:20px;">
        <tr>
          {stat_box("&#128218; Pages Completed", data['total_pages'])}
          {stat_box("&#127941; Mastery Checks", data['total_mastery'])}
          {stat_box("&#11088; Avg Mathlete Score", f"{data['avg_score']}/3" if data['avg_score'] else "N/A")}
        </tr>
      </table>
      {below_mathlete_html}
      {assessment_section}
    {section_end()}

    <!-- INSTRUCTORS -->
    {section("Instructors", "Workload breakdown")}
      {history_block}
      <table width="100%" cellpadding="0" cellspacing="0">
        <thead>
          <tr style="background:#fafafa;">
            <th style="text-align:left;padding:6px 8px;font-size:12px;color:#555;border-bottom:2px solid #e0e0e0;">Instructor</th>
            <th style="text-align:left;padding:6px 8px;font-size:12px;color:#555;border-bottom:2px solid #e0e0e0;">Students</th>
            <th style="text-align:left;padding:6px 8px;font-size:12px;color:#555;border-bottom:2px solid #e0e0e0;">Avg Pages</th>
            <th style="text-align:left;padding:6px 8px;font-size:12px;color:#555;border-bottom:2px solid #e0e0e0;">Names</th>
          </tr>
        </thead>
        <tbody>{instructor_rows}</tbody>
      </table>
      <table width="100%" cellpadding="0" cellspacing="0" style="margin-top:14px;"><tr>
        {stat_box("Avg Pages / Session", f"{data['total_pages']/data['total_sessions']:.1f}" if data['total_sessions'] else "&mdash;", data['report_date'])}
      </tr></table>
    {section_end()}


  </div>
</div>
</body>
</html>"""


def send_report(data: dict, ai: dict, enrollment_data: dict = None,
                report_date: date = None, history: list[dict] = None,
                absences=None) -> None:
    if report_date is None:
        report_date = date.today()

    recipients = [r.strip() for r in RECIPIENTS.split(",") if r.strip()]
    subject    = f"Daily Summary \u2014 {CENTER_NAME} \u2014 {data['report_date']}"
    html_body  = render_email(data, ai, enrollment_data or {}, history or [], absences)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = SMTP_USER
    msg["To"]      = ", ".join(recipients)
    msg.attach(MIMEText(html_body, "html"))

    print(f"[send] Sending to: {', '.join(recipients)}")
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as server:
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_USER, recipients, msg.as_string())
    print("[send] Email sent successfully.")


if __name__ == "__main__":
    import sys
    from parse import parse_report
    from parse_enrollment import parse_enrollment_report
    from generate import generate_all
    dwp_path        = sys.argv[1] if len(sys.argv) > 1 else "downloads/radius_today.xlsx"
    enrollment_path = sys.argv[2] if len(sys.argv) > 2 else "downloads/enrollment_today.xlsx"
    center          = sys.argv[3] if len(sys.argv) > 3 else "Teaneck"
    data            = parse_report(dwp_path)
    enrollment_data = parse_enrollment_report(enrollment_path, center)
    ai              = generate_all(data)
    send_report(data, ai, enrollment_data)
