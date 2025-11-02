import logging
from datetime import datetime, timedelta
from typing import List, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from models import Appointment, AppointmentStatus, SessionLocal

logger = logging.getLogger("appointments")


def create_appointment(
    customer_name: str,
    service: str,
    appointment_date: datetime,
    appointment_time: str,
    customer_phone: Optional[str] = None,
    duration_minutes: int = 60,
    notes: Optional[str] = None,
    customer_session_id: Optional[str] = None,
) -> Appointment:
    if not customer_name or not customer_name.strip():
        raise ValueError("Customer name is required")
    if not service or not service.strip():
        raise ValueError("Service is required")
    if not appointment_time or not appointment_time.strip():
        raise ValueError("Appointment time is required")
    customer_name = customer_name.strip()
    service = service.strip()
    appointment_time = appointment_time.strip()
    now = datetime.utcnow()
    if appointment_date.date() < now.date():
        raise ValueError(f"Cannot book appointment in the past. Date {appointment_date.date()} is before today {now.date()}")
    if len(customer_name) > 200:
        logger.warning(f"Customer name truncated from {len(customer_name)} to 200 characters")
        customer_name = customer_name[:200]
    if len(service) > 200:
        logger.warning(f"Service truncated from {len(service)} to 200 characters")
        service = service[:200]
    if customer_phone and len(customer_phone) > 50:
        logger.warning(f"Phone truncated from {len(customer_phone)} to 50 characters")
        customer_phone = customer_phone[:50]
    if notes and len(notes) > 2000:
        logger.warning(f"Notes truncated from {len(notes)} to 2000 characters")
        notes = notes[:2000]
    db: Session = SessionLocal()
    try:
        appointment = Appointment(
            id=str(uuid4()),
            customer_name=customer_name,
            customer_phone=customer_phone,
            service=service,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
            duration_minutes=duration_minutes,
            notes=notes,
            status=AppointmentStatus.CONFIRMED.value,
            customer_session_id=customer_session_id[:200] if customer_session_id else None,
        )
        db.add(appointment)
        db.commit()
        db.refresh(appointment)
        logger.info(
            f"Created appointment {appointment.id} for {customer_name} on {appointment_date} at {appointment_time}"
        )
        return appointment
    except Exception as e:
        db.rollback()
        logger.error(
            f"Error creating appointment for {customer_name} on {appointment_date} at {appointment_time}: {e}",
            exc_info=True
        )
        raise
    finally:
        db.close()


def get_all_appointments(
    status: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
) -> List[Appointment]:
    db: Session = SessionLocal()
    try:
        query = db.query(Appointment)
        if status:
            query = query.filter(Appointment.status == status)
        if date_from:
            query = query.filter(Appointment.appointment_date >= date_from)
        if date_to:
            query = query.filter(Appointment.appointment_date <= date_to)
        appointments = query.order_by(Appointment.appointment_date.asc()).all()
        return appointments
    finally:
        db.close()


def find_appointments_by_customer(
    customer_name: str,
    status: Optional[str] = "CONFIRMED",
    limit: int = 10,
) -> List[Appointment]:
    db: Session = SessionLocal()
    try:
        query = db.query(Appointment).filter(
            Appointment.customer_name.ilike(f"%{customer_name}%")
        )
        if status:
            query = query.filter(Appointment.status == status)
        appointments = query.order_by(Appointment.created_at.desc()).limit(limit).all()
        return appointments
    finally:
        db.close()


def find_appointment_by_customer_and_date(
    customer_name: str,
    appointment_date: datetime,
    appointment_time: Optional[str] = None,
) -> Optional[Appointment]:
    db: Session = SessionLocal()
    try:
        target_date = appointment_date.date()
        start_of_day = datetime(target_date.year, target_date.month, target_date.day, 0, 0, 0)
        end_of_day = datetime(target_date.year, target_date.month, target_date.day, 23, 59, 59)
        query = db.query(Appointment).filter(
            Appointment.customer_name.ilike(f"%{customer_name}%"),
            Appointment.appointment_date >= start_of_day,
            Appointment.appointment_date <= end_of_day,
            Appointment.status == "CONFIRMED"
        )
        if appointment_time:
            query = query.filter(Appointment.appointment_time == appointment_time)
        appointment = query.order_by(Appointment.created_at.desc()).first()
        return appointment
    finally:
        db.close()


def get_appointment(appointment_id: str) -> Optional[Appointment]:
    db: Session = SessionLocal()
    try:
        return db.query(Appointment).filter(Appointment.id == appointment_id).first()
    finally:
        db.close()


def update_appointment(
    appointment_id: str,
    customer_name: Optional[str] = None,
    service: Optional[str] = None,
    appointment_date: Optional[datetime] = None,
    appointment_time: Optional[str] = None,
    customer_phone: Optional[str] = None,
    duration_minutes: Optional[int] = None,
    notes: Optional[str] = None,
    status: Optional[str] = None,
) -> Optional[Appointment]:
    db: Session = SessionLocal()
    try:
        appointment = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if not appointment:
            logger.error(f"Appointment {appointment_id} not found")
            return None
        if customer_name is not None:
            appointment.customer_name = customer_name
        if service is not None:
            appointment.service = service
        if appointment_date is not None:
            appointment.appointment_date = appointment_date
        if appointment_time is not None:
            appointment.appointment_time = appointment_time
        if customer_phone is not None:
            appointment.customer_phone = customer_phone
        if duration_minutes is not None:
            appointment.duration_minutes = duration_minutes
        if notes is not None:
            appointment.notes = notes
        if status is not None:
            appointment.status = status
        appointment.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(appointment)
        logger.info(f"Updated appointment {appointment_id}")
        return appointment
    finally:
        db.close()


def cancel_appointment(appointment_id: str) -> Optional[Appointment]:
    return update_appointment(appointment_id, status=AppointmentStatus.CANCELLED.value)


def complete_appointment(appointment_id: str) -> Optional[Appointment]:
    return update_appointment(appointment_id, status=AppointmentStatus.COMPLETED.value)


def delete_appointment(appointment_id: str) -> bool:
    db: Session = SessionLocal()
    try:
        appointment = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if not appointment:
            logger.error(f"Appointment {appointment_id} not found")
            return False
        db.delete(appointment)
        db.commit()
        logger.info(f"Deleted appointment {appointment_id}")
        return True
    finally:
        db.close()


def get_upcoming_appointments(days: int = 7) -> List[Appointment]:
    db: Session = SessionLocal()
    try:
        from datetime import timedelta
        now = datetime.utcnow()
        future_date = now + timedelta(days=days)
        appointments = (
            db.query(Appointment)
            .filter(
                Appointment.status == AppointmentStatus.CONFIRMED.value,
                Appointment.appointment_date >= now,
                Appointment.appointment_date <= future_date,
            )
            .order_by(Appointment.appointment_date.asc())
            .all()
        )
        return appointments
    finally:
        db.close()
