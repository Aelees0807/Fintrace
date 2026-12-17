import base64
from html import escape as html_escape
import logging
from typing import Any
from flask import current_app
import httpx
from app.services.report_exporters import format_indian_currency
from app.utils.supabase_rest import SupabaseRestError

logger = logging.getLogger("fintrace.email")

RESEND_ENDPOINT = "https://api.resend.com/emails"


def _build_report_email_html(
    *,
    recipient_name: str,
    report_title: str,
    period_start: str,
    period_end: str,
    summary: dict[str, Any],
    currency: str,
    attached: bool,
    download_url: str,
) -> str:
    safe_name = html_escape(recipient_name or "there")
    safe_title = html_escape(report_title)
    income_str = format_indian_currency(summary.get("total_income", "0.00"), currency)
    expense_str = format_indian_currency(summary.get("total_expenses", "0.00"), currency)
    savings_str = format_indian_currency(summary.get("savings", "0.00"), currency)
    rate_str = f"{summary.get('savings_rate', '0.00')}%"

    delivery_note = (
        "Your requested report file is attached directly to this email."
        if attached
        else (
            "Your report exceeded email attachment size limits and is stored privately in your Fintrace account. "
            f'Sign in to download it securely: <a href="{html_escape(download_url)}" style="color:#0F766E;font-weight:700;">Open Report in Fintrace</a>'
        )
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8" /><title>{safe_title}</title></head>
<body style="margin:0;padding:0;background-color:#F8FAFC;font-family:'Helvetica Neue',Arial,sans-serif;color:#0F172A;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:28px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:580px;background-color:#FFFFFF;border:1px solid #E2E8F0;border-radius:10px;overflow:hidden;">
          <tr>
            <td style="background-color:#0F172A;padding:20px 24px;color:#FFFFFF;">
              <div style="font-size:12px;font-weight:700;letter-spacing:1.2px;color:#5EEAD4;">FINTRACE</div>
              <h1 style="margin:4px 0 0 0;font-size:20px;font-weight:700;">{safe_title}</h1>
              <div style="font-size:12px;color:#CBD5E1;margin-top:4px;">Reporting Period: {period_start} to {period_end}</div>
            </td>
          </tr>
          <tr>
            <td style="padding:24px;">
              <p style="margin:0 0 16px 0;font-size:14px;color:#334155;">Hello {safe_name},</p>
              <p style="margin:0 0 18px 0;font-size:14px;color:#334155;">Here is your financial summary for <strong>{period_start}</strong> to <strong>{period_end}</strong>:</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse;margin-bottom:18px;">
                <tr>
                  <td style="padding:10px;border:1px solid #E2E8F0;background:#F8FAFC;font-size:12px;color:#64748B;">Total Income</td>
                  <td style="padding:10px;border:1px solid #E2E8F0;background:#F8FAFC;font-size:14px;font-weight:700;color:#16A34A;text-align:right;">{income_str}</td>
                </tr>
                <tr>
                  <td style="padding:10px;border:1px solid #E2E8F0;font-size:12px;color:#64748B;">Total Expenses</td>
                  <td style="padding:10px;border:1px solid #E2E8F0;font-size:14px;font-weight:700;color:#DC2626;text-align:right;">{expense_str}</td>
                </tr>
                <tr>
                  <td style="padding:10px;border:1px solid #E2E8F0;background:#F8FAFC;font-size:12px;color:#64748B;">Net Savings ({rate_str})</td>
                  <td style="padding:10px;border:1px solid #E2E8F0;background:#F8FAFC;font-size:14px;font-weight:700;color:#0F766E;text-align:right;">{savings_str}</td>
                </tr>
              </table>
              <p style="margin:0;font-size:13px;line-height:1.5;color:#475569;padding:12px;background:#F1F5F9;border-radius:6px;">{delivery_note}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:14px 24px;background:#F8FAFC;border-top:1px solid #E2E8F0;font-size:11px;color:#64748B;">
              Fintrace — Follow Every Financial Move. Automated report delivery configured in your workspace.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def _resend_config() -> tuple[str, str, str]:
    api_key = (current_app.config.get("RESEND_API_KEY") or "").strip()
    from_email = (current_app.config.get("REPORT_FROM_EMAIL") or "").strip()
    from_name = (current_app.config.get("REPORT_FROM_NAME") or "Fintrace").strip()
    if not api_key or not from_email:
        raise SupabaseRestError(
            "EMAIL_NOT_CONFIGURED",
            "Resend email delivery is not configured (set RESEND_API_KEY and REPORT_FROM_EMAIL in backend .env).",
            503,
        )
    return api_key, from_email, from_name


def _post_resend_email(payload: dict[str, Any], *, api_key: str) -> dict[str, Any]:
    """Send an email via Resend HTTP API without logging payload secrets or OTPs."""
    try:
        resp = httpx.post(
            RESEND_ENDPOINT,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=15.0,
        )
    except httpx.RequestError as exc:
        logger.error("Network error sending Resend email: %s", type(exc).__name__)
        raise SupabaseRestError("EMAIL_DELIVERY_FAILED", "Unable to reach Resend email service.", 502) from exc

    if resp.status_code not in (200, 201, 202):
        logger.warning("Resend API returned status=%s", resp.status_code)
        raise SupabaseRestError("EMAIL_DELIVERY_FAILED", "Email delivery rejected by Resend provider.", 502)

    return resp.json() if resp.content else {}


def _build_security_otp_email_html(
    *,
    recipient_name: str,
    otp_code: str,
    expires_minutes: int,
    operation_label: str,
) -> str:
    safe_name = html_escape(recipient_name or "there")
    safe_operation = html_escape(operation_label)
    safe_otp = html_escape(otp_code)

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8" /><title>Fintrace Security Verification</title></head>
<body style="margin:0;padding:0;background-color:#F8FAFC;font-family:'Helvetica Neue',Arial,sans-serif;color:#0F172A;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:28px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background-color:#FFFFFF;border:1px solid #E2E8F0;border-radius:10px;overflow:hidden;">
          <tr>
            <td style="background-color:#0F172A;padding:20px 24px;color:#FFFFFF;">
              <div style="font-size:12px;font-weight:700;letter-spacing:1.2px;color:#5EEAD4;">FINTRACE</div>
              <h1 style="margin:4px 0 0 0;font-size:20px;font-weight:700;">Security Verification Required</h1>
              <div style="font-size:12px;color:#CBD5E1;margin-top:4px;">Operation: {safe_operation}</div>
            </td>
          </tr>
          <tr>
            <td style="padding:24px;">
              <p style="margin:0 0 14px 0;font-size:14px;color:#334155;">Hello {safe_name},</p>
              <p style="margin:0 0 18px 0;font-size:14px;line-height:1.55;color:#334155;">
                Your Fintrace verification code is valid for <strong>{expires_minutes} minutes</strong>.
                Use this code to authorize deletion of your expense transactions.
              </p>
              <div style="margin:18px 0;padding:18px;border:2px dashed #0F766E;border-radius:8px;background-color:#F0FDFA;text-align:center;">
                <div style="font-size:11px;font-weight:700;letter-spacing:1px;text-transform:uppercase;color:#0F766E;margin-bottom:6px;">One-Time Verification Code</div>
                <div style="font-size:32px;font-weight:800;letter-spacing:8px;color:#0F172A;font-family:monospace;">{safe_otp}</div>
              </div>
              <p style="margin:0;font-size:13px;line-height:1.5;color:#991B1B;padding:12px;background:#FEF2F2;border:1px solid #FECACA;border-radius:6px;">
                If you did not request this action, ignore this email and secure your account immediately.
              </p>
            </td>
          </tr>
          <tr>
            <td style="padding:14px 24px;background:#F8FAFC;border-top:1px solid #E2E8F0;font-size:11px;color:#64748B;">
              Fintrace — Follow Every Financial Move. Never share this code with anyone.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def _build_notification_email_content(
    *,
    recipient_name: str,
    title: str,
    message: str,
    category: str,
    priority: str,
    action_url: str,
) -> tuple[str, str]:
    safe_name = html_escape(recipient_name or "there")
    safe_title = html_escape(title)
    safe_message = html_escape(message)
    safe_category = html_escape(category.capitalize())
    safe_url = html_escape(action_url)

    priority_styles = {
        "informational": ("#0F766E", "#F0FDFA", "INFO"),
        "success": ("#15803D", "#F0FDF4", "SUCCESS"),
        "warning": ("#B45309", "#FFFBEB", "WARNING"),
        "critical": ("#B91C1C", "#FEF2F2", "CRITICAL"),
    }
    accent, tint, badge_label = priority_styles.get(priority, priority_styles["informational"])

    html_body = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8" /><title>{safe_title}</title></head>
<body style="margin:0;padding:0;background-color:#F8FAFC;font-family:'Helvetica Neue',Arial,sans-serif;color:#0F172A;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:28px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background-color:#FFFFFF;border:1px solid #E2E8F0;border-radius:10px;overflow:hidden;">
          <tr>
            <td style="background-color:#0F172A;padding:20px 24px;color:#FFFFFF;">
              <div style="font-size:12px;font-weight:700;letter-spacing:1.2px;color:#5EEAD4;">FINTRACE • {safe_category.upper()}</div>
              <h1 style="margin:6px 0 0 0;font-size:19px;font-weight:700;">{safe_title}</h1>
            </td>
          </tr>
          <tr>
            <td style="padding:24px;">
              <div style="display:inline-block;padding:4px 10px;border-radius:999px;background:{tint};color:{accent};font-size:11px;font-weight:700;letter-spacing:0.6px;margin-bottom:14px;">
                {badge_label}
              </div>
              <p style="margin:0 0 12px 0;font-size:14px;color:#334155;">Hello {safe_name},</p>
              <p style="margin:0 0 20px 0;font-size:14px;line-height:1.6;color:#1E293B;padding:14px;border-left:4px solid {accent};background:#F8FAFC;border-radius:4px;">
                {safe_message}
              </p>
              <a href="{safe_url}" style="display:inline-block;padding:10px 18px;border-radius:6px;background-color:#0F766E;color:#FFFFFF;text-decoration:none;font-size:13px;font-weight:700;">
                View in Fintrace
              </a>
            </td>
          </tr>
          <tr>
            <td style="padding:14px 24px;background:#F8FAFC;border-top:1px solid #E2E8F0;font-size:11px;color:#64748B;">
              Fintrace — Follow Every Financial Move. Manage alert channels anytime under Settings &rarr; Notifications.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    text_body = (
        f"FINTRACE [{badge_label}] - {category.capitalize()}\n\n"
        f"Hello {recipient_name or 'there'},\n\n"
        f"{title}\n"
        f"{message}\n\n"
        f"Open in Fintrace: {action_url}\n\n"
        "Manage your notification preferences under Settings -> Notifications."
    )
    return html_body, text_body


def send_notification_email(
    *,
    recipient_email: str,
    recipient_name: str,
    title: str,
    message: str,
    category: str = "budgets",
    priority: str = "informational",
    action_path: str = "/notifications",
) -> dict[str, Any]:
    """Send branded HTML + plain-text notification email via configured Resend provider."""
    api_key, from_email, from_name = _resend_config()
    frontend_url = (current_app.config.get("FRONTEND_URL") or "http://localhost:5173").strip().rstrip("/")
    rel = action_path if str(action_path).startswith("/") else f"/{action_path}"
    full_url = f"{frontend_url}{rel}"

    html_body, text_body = _build_notification_email_content(
        recipient_name=recipient_name,
        title=title,
        message=message,
        category=category,
        priority=priority,
        action_url=full_url,
    )

    subject_prefix = "[Action Required]" if priority == "critical" else "[Fintrace Alert]"
    payload: dict[str, Any] = {
        "from": f"{from_name} <{from_email}>",
        "to": [recipient_email],
        "subject": f"{subject_prefix} {title}",
        "html": html_body,
        "text": text_body,
    }
    body = _post_resend_email(payload, api_key=api_key)
    return {"message_id": body.get("id") or ""}


def send_security_otp_email(
    *,
    recipient_email: str,
    recipient_name: str,
    otp_code: str,
    expires_minutes: int = 5,
    operation_label: str = "Delete All Expense Transactions",
) -> dict[str, Any]:
    """Send a 6-digit security verification OTP via configured Resend provider."""
    api_key, from_email, from_name = _resend_config()
    html_body = _build_security_otp_email_html(
        recipient_name=recipient_name,
        otp_code=otp_code,
        expires_minutes=expires_minutes,
        operation_label=operation_label,
    )
    payload: dict[str, Any] = {
        "from": f"{from_name} <{from_email}>",
        "to": [recipient_email],
        "subject": "Fintrace Security Verification Code",
        "html": html_body,
    }
    body = _post_resend_email(payload, api_key=api_key)
    return {"message_id": body.get("id") or ""}


def send_report_email(
    *,
    recipient_email: str,
    recipient_name: str,
    report_title: str,
    period_start: str,
    period_end: str,
    summary: dict[str, Any],
    currency: str,
    report_id: str,
    file_name: str,
    file_bytes: bytes,
    mime_type: str,
) -> dict[str, Any]:
    """Send scheduled or test financial report via Resend HTTP API cleanly."""
    api_key, from_email, from_name = _resend_config()
    frontend_url = (current_app.config.get("FRONTEND_URL") or "http://localhost:5173").strip().rstrip("/")
    max_attach = int(current_app.config.get("MAX_EMAIL_ATTACHMENT_BYTES") or (5 * 1024 * 1024))

    attach_file = len(file_bytes) <= max_attach
    download_url = f"{frontend_url}/reports?download={report_id}"
    html_body = _build_report_email_html(
        recipient_name=recipient_name,
        report_title=report_title,
        period_start=period_start,
        period_end=period_end,
        summary=summary,
        currency=currency,
        attached=attach_file,
        download_url=download_url,
    )

    payload: dict[str, Any] = {
        "from": f"{from_name} <{from_email}>",
        "to": [recipient_email],
        "subject": f"{report_title} ({period_start} to {period_end})",
        "html": html_body,
    }
    if attach_file:
        payload["attachments"] = [
            {
                "filename": file_name,
                "content": base64.b64encode(file_bytes).decode("ascii"),
                "type": mime_type,
            }
        ]

    body = _post_resend_email(payload, api_key=api_key)
    return {
        "message_id": body.get("id") or "",
        "attached": attach_file,
    }
