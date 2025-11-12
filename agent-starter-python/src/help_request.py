import logging
from datetime import datetime, timedelta
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from models import HelpRequest, RequestStatus, SessionLocal

logger = logging.getLogger("help_request")

TIMEOUT_SECONDS = 300

def create_help_request(
    question: str,
    conversation_context: Optional[str] = None,
    customer_name: Optional[str] = None,
    customer_session_id: Optional[str] = None,
) -> HelpRequest:
    if not question or not question.strip():
        raise ValueError("Question cannot be empty")
    question = question.strip()
    if len(question) > 1000:
        logger.warning(f"Question truncated from {len(question)} to 1000 characters")
        question = question[:1000]
    if conversation_context and len(conversation_context) > 5000:
        logger.warning(f"Conversation context truncated from {len(conversation_context)} to 5000 characters")
        conversation_context = conversation_context[:5000]
    db: Session = SessionLocal()
    try:
        timeout_at = datetime.utcnow() + timedelta(seconds=TIMEOUT_SECONDS)
        request = HelpRequest(
            id=str(uuid4()),
            question=question,
            conversation_context=conversation_context,
            customer_name=customer_name[:200] if customer_name else None,
            customer_session_id=customer_session_id[:200] if customer_session_id else None,
            status=RequestStatus.PENDING.value,
            timeout_at=timeout_at,
        )
        db.add(request)
        db.commit()
        db.refresh(request)
        logger.info(
            f"Created help request {request.id} for question: {question[:50]}... "
            f"(Status: {request.status}, Timeout at: {timeout_at})"
        )
        if request.status != RequestStatus.PENDING.value:
            logger.error(
                f"WARNING: Help request {request.id} was created with status {request.status} "
                f"instead of {RequestStatus.PENDING.value}"
            )
        try:
            simulate_supervisor_notification(request)
        except Exception as e:
            logger.warning(f"Failed to send supervisor notification: {e}")
        return request
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating help request: {e}", exc_info=True)
        raise
    finally:
        db.close()

def get_pending_requests() -> list[HelpRequest]:
    db: Session = SessionLocal()
    try:
        requests = (
            db.query(HelpRequest)
            .filter(HelpRequest.status == RequestStatus.PENDING.value)
            .order_by(HelpRequest.created_at.desc())
            .all()
        )
        logger.debug(f"Found {len(requests)} pending requests")
        return requests
    except Exception as e:
        logger.error(f"Error fetching pending requests: {e}", exc_info=True)
        return []
    finally:
        db.close()

def get_request(request_id: str) -> Optional[HelpRequest]:
    db: Session = SessionLocal()
    try:
        return db.query(HelpRequest).filter(HelpRequest.id == request_id).first()
    finally:
        db.close()

def get_resolved_requests_for_session(
    customer_session_id: str,
    delivered: bool = False,
) -> list[HelpRequest]:
    """Get resolved help requests for a specific session that haven't been delivered yet.
    
    Args:
        customer_session_id: The session/room ID to get requests for
        delivered: If False, only get requests that haven't been delivered yet
    """
    db: Session = SessionLocal()
    try:
        query = db.query(HelpRequest).filter(
            HelpRequest.customer_session_id == customer_session_id,
            HelpRequest.status == RequestStatus.RESOLVED.value,
            HelpRequest.supervisor_response.isnot(None),
        )
        if not delivered:
            query = query.filter(HelpRequest.answer_delivered == False)
        requests = query.order_by(HelpRequest.resolved_at.asc()).all()
        return requests
    except Exception as e:
        logger.error(f"Error fetching resolved requests for session: {e}", exc_info=True)
        return []
    finally:
        db.close()

def mark_answer_delivered(request_id: str) -> bool:
    """Mark a help request's answer as delivered to the customer during the call."""
    db: Session = SessionLocal()
    try:
        request = db.query(HelpRequest).filter(HelpRequest.id == request_id).first()
        if not request:
            logger.error(f"Request {request_id} not found")
            return False
        request.answer_delivered = True
        db.commit()
        logger.info(f"Marked request {request_id} answer as delivered")
        return True
    except Exception as e:
        db.rollback()
        logger.error(f"Error marking answer as delivered: {e}", exc_info=True)
        return False
    finally:
        db.close()

def resolve_request(request_id: str, supervisor_response: str) -> Optional[HelpRequest]:
    if not supervisor_response or not supervisor_response.strip():
        logger.warning(f"Empty supervisor response for request {request_id}")
        raise ValueError("Supervisor response cannot be empty")
    supervisor_response = supervisor_response.strip()
    if len(supervisor_response) > 5000:
        logger.warning(f"Supervisor response truncated from {len(supervisor_response)} to 5000 characters")
        supervisor_response = supervisor_response[:5000]
    db: Session = SessionLocal()
    try:
        request = db.query(HelpRequest).filter(HelpRequest.id == request_id).first()
        if not request:
            logger.error(f"Request {request_id} not found")
            return None
        if request.status != RequestStatus.PENDING.value:
            logger.warning(
                f"Request {request_id} is not pending (status: {request.status}), cannot resolve"
            )
            return None
        request.status = RequestStatus.RESOLVED.value
        request.supervisor_response = supervisor_response
        request.resolved_at = datetime.utcnow()
        db.commit()
        db.refresh(request)
        logger.info(f"Resolved help request {request_id}")
        try:
            simulate_caller_followup(request)
        except Exception as e:
            logger.warning(f"Failed to send caller follow-up: {e}")
        return request
    except Exception as e:
        db.rollback()
        logger.error(f"Error resolving request {request_id}: {e}", exc_info=True)
        raise
    finally:
        db.close()

def mark_request_unresolved(request_id: str, reason: str = "timeout") -> Optional[HelpRequest]:
    db: Session = SessionLocal()
    try:
        request = db.query(HelpRequest).filter(HelpRequest.id == request_id).first()
        if not request:
            return None
        request.status = RequestStatus.UNRESOLVED.value if reason == "manual" else RequestStatus.TIMEOUT.value
        request.resolved_at = datetime.utcnow()
        db.commit()
        db.refresh(request)
        logger.info(f"Marked request {request_id} as {request.status}")
        if reason == "timeout":
            simulate_timeout_followup(request)
        return request
    finally:
        db.close()

def check_timeouts():
    db: Session = SessionLocal()
    try:
        now = datetime.utcnow()
        expired_requests = (
            db.query(HelpRequest)
            .filter(
                HelpRequest.status == RequestStatus.PENDING.value,
                HelpRequest.timeout_at <= now,
            )
            .all()
        )
        expired_count = 0
        for request in expired_requests:
            try:
                mark_request_unresolved(request.id, reason="timeout")
                expired_count += 1
            except Exception as e:
                logger.error(f"Error marking request {request.id} as timed out: {e}", exc_info=True)
        if expired_requests:
            logger.info(f"Checked timeouts: {expired_count}/{len(expired_requests)} requests expired successfully")
        return expired_count
    except Exception as e:
        logger.error(f"Error checking timeouts: {e}", exc_info=True)
        return 0
    finally:
        db.close()

def simulate_supervisor_notification(request: HelpRequest):
    logger.info(
        f"[SIMULATED SMS TO SUPERVISOR] "
        f"Hey, I need help answering: {request.question}"
    )

def simulate_caller_followup(request: HelpRequest):
    logger.info(
        f"[SIMULATED SMS TO CALLER] "
        f"Customer: {request.customer_name or 'Unknown'}, "
        f"Session: {request.customer_session_id or 'N/A'} - "
        f"Here's the answer: {request.supervisor_response}"
    )

def simulate_timeout_followup(request: HelpRequest):
    logger.info(
        f"[SIMULATED SMS TO CALLER - TIMEOUT] "
        f"Customer: {request.customer_name or 'Unknown'}, "
        f"Session: {request.customer_session_id or 'N/A'} - "
        f"Sorry, I couldn't get an answer. Please call back."
    )

