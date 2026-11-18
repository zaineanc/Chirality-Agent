import re
import html
import smtplib
from datetime import date
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from ..core.config import SENDER_EMAIL, GMAIL_APP_PASSWORD, EMAIL_ALLOWED_DOMAINS
from .output import split_answer, link_sources
from .prompt import OPERATOR_FIELDS, NOT_IN_SOURCES


_heading = re.compile(r"^(#{1,4})\s+(.*?)\s*$", re.MULTILINE)


def _section_level(text):
    """The heading level the report's sections use (the prompt asks for ###; models sometimes write ##)."""
    levels = [len(m.group(1)) for m in _heading.finditer(text)]
    if not levels:
        return 3
    return min(levels)


def format_report_to_html(text, source_map):
    text = html.escape(text)
    level = _section_level(text)

    def heading(match):  # sections become <h2>, anything under them (e.g. one heading per operator) <h3>
        tag = "h3"
        if len(match.group(1)) <= level:
            tag = "h2"
        return f"<{tag}>{match.group(2)}</{tag}>"
    text = _heading.sub(heading, text)
    text = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"^\s*[-*] (.*)$", r"<li>\1</li>", text, flags=re.MULTILINE)
    text = re.sub(r"(?:<li>.*</li>\n?)+", lambda m: f"<ul>{m.group(0)}</ul>", text)
    text = link_sources(text, source_map, fmt="html")
    return text.replace("\n", "<br>")


def build_table_html(operators, source_map):
    # Hide columns with no evidence for any operator, so the MVP table stays readable
    fields = [f for f in OPERATOR_FIELDS
              if any(str(row.get(f, "")).strip() not in ("", NOT_IN_SOURCES) for row in operators)]

    head = "".join(f'<th style="text-align:left;padding:6px;border-bottom:1px solid #ccc;">'
                   f'{f.replace("_", " ").title()}</th>' for f in fields)
    rows = ""
    for row in operators:
        cells = "".join(
            f'<td style="padding:6px;border-bottom:1px solid #eee;vertical-align:top;">'
            f'{link_sources(html.escape(str(row.get(f, ""))), source_map, fmt="html")}</td>'
            for f in fields
        )
        rows += f"<tr>{cells}</tr>"

    return f'<table style="border-collapse:collapse;font-size:13px;"><tr>{head}</tr>{rows}</table>'


def split_summary(report):
    """(summary, rest of the report): the SUMMARY section goes at the top of the email, above the table. It ends at
    the next heading of the same or a higher level, whether the sections use ### (as asked) or ##."""
    match = re.search(r"^(#{1,4})\s*SUMMARY\s*$", report, flags=re.MULTILINE | re.IGNORECASE)
    if not match:
        return "", report
    level = len(match.group(1))
    end = re.compile(rf"^#{{1,{level}}}\s", re.MULTILINE).search(report, match.end())
    stop = len(report)  # no later heading: the summary runs to the end
    if end:
        stop = end.start()
    return report[match.end():stop].strip(), (report[:match.start()] + report[stop:]).strip()


def build_email_from_body(raw_body, source_map, data_note=""):
    table, report = split_answer(raw_body)
    operators = table.get("operators", [])
    summary, report = split_summary(report)

    parts = ['<html><body style="font-family: Arial, sans-serif; line-height:1.5;">']
    if data_note:
        parts.append(f'<p style="color:#666; font-size:12px;">{html.escape(data_note)}</p>')
    if summary:
        parts.append("<h2>Summary</h2>" + format_report_to_html(summary, source_map))
    if operators:
        parts.append("<h2>Operators</h2>" + build_table_html(operators, source_map))
    parts.append('<h2>Detailed Report</h2><div style="background:#f6f6f6; padding:15px; border-radius:8px;">')
    parts.append(format_report_to_html(report, source_map) + "</div>")

    parts.append("<h2>Sources</h2><ul>")
    for sid, info in source_map.items():
        parts.append(f'<li><b>{sid}</b> — <a href="{info["url"]}" target="_blank">{html.escape(info["source"])}</a>'
                     f' (retrieved {info.get("retrieved_at")})</li>')
    parts.append("</ul></body></html>")

    return "".join(parts)


def check_recipients(recipients):
    """Raise ValueError if any recipient is outside EMAIL_ALLOWED_DOMAINS (no restriction when it isn't set)."""
    if not EMAIL_ALLOWED_DOMAINS:
        return
    outside = [r for r in recipients if r.rsplit("@", 1)[-1].lower() not in EMAIL_ALLOWED_DOMAINS]
    if outside:
        allowed = ", ".join(f"@{d}" for d in EMAIL_ALLOWED_DOMAINS)
        raise ValueError(f"Reports can only be emailed to {allowed} addresses; not allowed: {', '.join(outside)}")


def send_email(body, sources, receiver_email_list, data_note="", scope=""):
    if not (SENDER_EMAIL and GMAIL_APP_PASSWORD and receiver_email_list):
        raise ValueError("Set SENDER_EMAIL, GMAIL_APP_PASSWORD and EMAIL_RECIPIENTS in .env")
    check_recipients(receiver_email_list)

    html_body = build_email_from_body(body, sources, data_note)
    scope_part = ""
    if scope:
        scope_part = scope + " — "
    subject = f"Operator Intelligence Report — {scope_part}{date.today().isoformat()}"

    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(SENDER_EMAIL, GMAIL_APP_PASSWORD)
        for email in receiver_email_list:
            msg = MIMEMultipart("alternative")
            msg["From"] = SENDER_EMAIL
            msg["To"] = email
            msg["Subject"] = subject
            msg.attach(MIMEText(html_body, "html"))
            server.sendmail(SENDER_EMAIL, email, msg.as_string())
            print(f"Email sent to {email}")
