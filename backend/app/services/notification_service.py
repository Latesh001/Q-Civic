"""Real-time WebSocket connection manager and multi-channel notification + return-email dispatcher."""
import json
import smtplib
import threading
from email.message import EmailMessage
from typing import Dict, Optional, Set
from fastapi import WebSocket

from .. import database as app_db
from ..config import settings
from ..database import Session
from ..models import Complaint, EmailDispatchLog, Notification, User


class WebSocketManager:
    def __init__(self) -> None:
        self._user_connections: Dict[int, Set[WebSocket]] = {}
        self._broadcast_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket, user_id: Optional[int] = None) -> None:
        await websocket.accept()
        if user_id is not None:
            self._user_connections.setdefault(user_id, set()).add(websocket)
        else:
            self._broadcast_connections.add(websocket)

    def disconnect(self, websocket: WebSocket, user_id: Optional[int] = None) -> None:
        if user_id is not None and user_id in self._user_connections:
            self._user_connections[user_id].discard(websocket)
        self._broadcast_connections.discard(websocket)

    async def send_to_user(self, user_id: int, event: dict) -> None:
        sockets = list(self._user_connections.get(user_id, set()))
        payload = json.dumps(event)
        for ws in sockets:
            try:
                await ws.send_text(payload)
            except Exception:
                self._user_connections.get(user_id, set()).discard(ws)

    async def broadcast(self, event: dict) -> None:
        payload = json.dumps(event)
        for ws in list(self._broadcast_connections):
            try:
                await ws.send_text(payload)
            except Exception:
                self._broadcast_connections.discard(ws)


ws_manager = WebSocketManager()


def create_notification(
    db: Session,
    user_id: int,
    title: str,
    message: str,
    related_complaint_id: Optional[int] = None,
    channel: str = "in_app",
) -> Notification:
    notif = Notification(
        user_id=user_id,
        title=title,
        message=message,
        related_complaint_id=related_complaint_id,
        channel=channel,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    return notif


def _smtp_send_blocking(to_email: str, subject: str, body: str) -> str:
    smtp_host = settings.effective_smtp_host
    if not smtp_host:
        return "dev_outbox_recorded"
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.effective_smtp_sender
        msg["To"] = to_email
        msg.set_content(body)
        with smtplib.SMTP(smtp_host, settings.effective_smtp_port, timeout=8) as server:
            if settings.effective_smtp_tls:
                server.starttls()
            if settings.effective_smtp_user and settings.effective_smtp_password:
                server.login(settings.effective_smtp_user, settings.effective_smtp_password)
            server.send_message(msg)
        return "smtp_sent"
    except Exception:
        return "smtp_failed_fallback"


def send_email_message(to_email: str, subject: str, body: str, async_log_id: Optional[int] = None) -> str:
    """Dispatches email asynchronously via background thread when SMTP is configured so API requests stay fast."""
    smtp_host = settings.effective_smtp_host
    if not smtp_host:
        return "dev_outbox_recorded"

    def _worker():
        status = _smtp_send_blocking(to_email, subject, body)
        if async_log_id is not None:
            try:
                db_bg = app_db.SessionLocal()
                rec = db_bg.query(EmailDispatchLog).filter(EmailDispatchLog.id == async_log_id).first()
                if rec:
                    rec.delivery_mode = status
                    db_bg.commit()
                db_bg.close()
            except Exception:
                pass

    threading.Thread(target=_worker, daemon=True).start()
    return "smtp_sent"


def send_otp_email(to_email: str, full_name: str, otp_code: str, role_label: str = "citizen", purpose: str = "register") -> str:
    if purpose == "register":
        action = "Account Registration Verification"
    elif purpose == "login":
        action = "Sign-In Verification"
    else:
        action = "Password Recovery Verification"
    subject = f"[Q-Civic] {action} OTP: {otp_code}"
    body = (
        f"Hello {full_name},\n\n"
        f"Your Q-Civic {action} code for role ({role_label}) is: {otp_code}\n\n"
        f"This OTP expires in 15 minutes. Enter it on the verification screen to activate your account and sign in.\n\n"
        f"— Q-Civic Municipal Resolution System"
    )
    return send_email_message(to_email, subject, body)


def send_complaint_status_email(
    db: Session,
    complaint: Complaint,
    notes: str = "",
) -> Optional[EmailDispatchLog]:
    """
    Sends a return email to the citizen's registered email address whenever a complaint
    is submitted, under review, verified, prioritized, assigned, in progress, resolved,
    closed, rejected, duplicated, awaiting evidence, reopened, or escalated.
    Uses SMTP if configured; otherwise records an auditable email dispatch receipt.
    """
    citizen = complaint.citizen or db.query(User).filter(User.id == complaint.citizen_id).first()
    if not citizen or not citizen.email:
        return None

    dept_name = complaint.department.name if complaint.department else "Municipal Routing Desk"
    subject = f"[Q-Civic {complaint.tracking_code}] Status Update: {complaint.status}"
    lines = [
        f"Dear {citizen.full_name},",
        "",
        f"Your civic complaint '{complaint.title}' (Tracking ID: {complaint.tracking_code}) is now in status: {complaint.status}.",
        f"Category: {complaint.category} | Department: {dept_name}",
        f"Ward / Area: {complaint.ward_name or complaint.city} ({complaint.latitude}, {complaint.longitude})",
        f"Severity: {complaint.severity_level} (Score: {complaint.priority_score})",
    ]
    if complaint.is_critical_hazard and complaint.escalation_reason:
        lines.append(f"Safety Escalation: {complaint.escalation_reason}")
    if complaint.rejection_reason:
        lines.append(f"Officer Reason / Guidance: {complaint.rejection_reason}")
    if notes:
        lines.append(f"Inspection / Process Note: {notes}")
    lines.extend(["", "You can view live updates and submit additional evidence or feedback in the Q-Civic Citizen Portal.", "— Q-Civic Municipal Resolution System"])
    body = "\n".join(lines)

    initial_mode = "smtp_queued" if settings.effective_smtp_host else "dev_outbox_recorded"

    email_log = EmailDispatchLog(
        complaint_id=complaint.id,
        recipient_user_id=citizen.id,
        recipient_email=citizen.email,
        complaint_status=complaint.status,
        subject=subject,
        body=body,
        delivery_mode=initial_mode,
    )
    db.add(email_log)
    db.add(
        Notification(
            user_id=citizen.id,
            title=f"Email Sent ({complaint.status})",
            message=f"Return email sent to {citizen.email}: {subject}",
            channel="email",
            related_complaint_id=complaint.id,
        )
    )
    db.commit()
    db.refresh(email_log)
    if settings.effective_smtp_host:
        send_email_message(citizen.email, subject, body, async_log_id=email_log.id)
    return email_log
