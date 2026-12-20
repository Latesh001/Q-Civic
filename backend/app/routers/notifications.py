from typing import Optional
from fastapi import APIRouter, Depends, HTTPException

from ..auth import check_rate_limit, get_current_user
from ..database import Session, get_db
from ..models import Complaint, EmailDispatchLog, Notification, User, UserRole

router = APIRouter(prefix="/notifications", tags=["Notifications"], dependencies=[Depends(check_rate_limit)])


@router.get("")
def list_my_notifications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "channel": n.channel,
            "related_complaint_id": n.related_complaint_id,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in items
    ]


@router.get("/emails")
def list_email_dispatch_logs(
    complaint_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(EmailDispatchLog)
    if current_user.role == UserRole.CITIZEN.value:
        q = q.filter(EmailDispatchLog.recipient_user_id == current_user.id)
    elif current_user.role != UserRole.SUPER_ADMIN.value and current_user.department_id:
        dept_cids = [c.id for c in db.query(Complaint.id).filter(Complaint.department_id == current_user.department_id).all()]
        q = q.filter((EmailDispatchLog.complaint_id.in_(dept_cids)) | (EmailDispatchLog.recipient_user_id == current_user.id))
    if complaint_id is not None:
        q = q.filter(EmailDispatchLog.complaint_id == complaint_id)
    logs = q.order_by(EmailDispatchLog.id.desc()).limit(50).all()
    return [
        {
            "id": e.id,
            "complaint_id": e.complaint_id,
            "recipient_email": e.recipient_email,
            "complaint_status": e.complaint_status,
            "subject": e.subject,
            "body": e.body,
            "delivery_mode": e.delivery_mode,
            "sent_at": e.sent_at.isoformat() if e.sent_at else None,
        }
        for e in logs
    ]


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.id == notification_id, Notification.user_id == current_user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}
