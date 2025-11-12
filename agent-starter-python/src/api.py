import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

src_dir = Path(__file__).parent
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from appointments import (
    cancel_appointment,
    complete_appointment,
    create_appointment,
    delete_appointment,
    find_appointments_by_customer,
    get_all_appointments,
    get_appointment,
    get_upcoming_appointments,
    update_appointment,
)
from help_request import (
    check_timeouts,
    get_pending_requests,
    get_request,
    get_resolved_requests_for_session,
    resolve_request,
)
from knowledge_base import (
    add_knowledge,
    get_all_knowledge,
    get_knowledge_entry,
)
from models import AppointmentStatus, RequestStatus, init_db

logger = logging.getLogger("api")

init_db()
logger.info("Database initialized")

timeout_task = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global timeout_task
    timeout_task = asyncio.create_task(timeout_checker())
    logger.info("Started background timeout checker")
    yield
    if timeout_task:
        timeout_task.cancel()
        try:
            await timeout_task
        except asyncio.CancelledError:
            pass
    logger.info("Stopped background timeout checker")

app = FastAPI(
    title="AI Supervisor API",
    description="API for human-in-the-loop AI supervisor system",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

async def timeout_checker():
    while True:
        try:
            check_timeouts()
            await asyncio.sleep(1)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Error in timeout checker: {e}")
            await asyncio.sleep(1)

class ResolveRequest(BaseModel):
    answer: str

class KnowledgeEntryCreate(BaseModel):
    question: str
    answer: str
    context: Optional[str] = None

class AppointmentCreate(BaseModel):
    customer_name: str
    service: str
    appointment_date: str
    appointment_time: str
    customer_phone: Optional[str] = None
    duration_minutes: int = 60
    notes: Optional[str] = None
    customer_session_id: Optional[str] = None

class AppointmentUpdate(BaseModel):
    customer_name: Optional[str] = None
    service: Optional[str] = None
    appointment_date: Optional[str] = None
    appointment_time: Optional[str] = None
    customer_phone: Optional[str] = None
    duration_minutes: Optional[int] = None
    notes: Optional[str] = None
    status: Optional[str] = None

@app.get("/")
async def root():
    return {
        "message": "AI Supervisor API",
        "status": "running",
        "endpoints": {
            "appointments": "/api/appointments",
            "requests": "/api/requests",
            "knowledge": "/api/knowledge",
        }
    }

@app.get("/api/health")
async def health_check():
    try:
        test_appointments = get_all_appointments()
        return {
            "status": "healthy",
            "database": "connected",
            "appointments_table": "exists",
            "appointments_count": len(test_appointments)
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return {
            "status": "unhealthy",
            "database": "error",
            "error": str(e)
        }

@app.get("/api/requests/pending")
async def get_pending():
    try:
        requests = get_pending_requests()
        return [req.to_dict() for req in requests]
    except Exception as e:
        logger.error(f"Error fetching pending requests: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error while fetching pending requests")

@app.get("/api/requests/{request_id}")
async def get_request_by_id(request_id: str):
    try:
        request = get_request(request_id)
        if not request:
            raise HTTPException(status_code=404, detail="Request not found")
        return request.to_dict()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching request {request_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error while fetching request")

@app.get("/api/requests/session/{session_id}/resolved")
async def get_resolved_for_session(session_id: str, delivered: Optional[bool] = None):
    """Get resolved help requests for a specific session.
    
    Args:
        session_id: The customer session/room ID
        delivered: If True, only get delivered requests. If False, only get undelivered. If None, get all.
    """
    try:
        if delivered is None:
            # Get both delivered and undelivered
            delivered_requests = get_resolved_requests_for_session(session_id, delivered=True)
            undelivered_requests = get_resolved_requests_for_session(session_id, delivered=False)
            all_requests = delivered_requests + undelivered_requests
        else:
            all_requests = get_resolved_requests_for_session(session_id, delivered=delivered)
        return [req.to_dict() for req in all_requests]
    except Exception as e:
        logger.error(f"Error fetching resolved requests for session {session_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error while fetching resolved requests")

@app.post("/api/requests/{request_id}/resolve")
async def resolve_request_by_id(request_id: str, data: ResolveRequest):
    try:
        request = resolve_request(request_id, data.answer)
        if not request:
            raise HTTPException(status_code=404, detail="Request not found or not pending")
        try:
            knowledge_entry = add_knowledge(
                question=request.question,
                answer=data.answer,
                context=request.conversation_context,
                source_request_id=request_id,
            )
            logger.info(f"Added knowledge entry from request {request_id}")
        except Exception as kb_error:
            logger.error(f"Failed to add knowledge entry from request {request_id}: {kb_error}")
            knowledge_entry = None
        result = {
            "request": request.to_dict(),
        }
        if knowledge_entry:
            result["knowledge_entry"] = knowledge_entry.to_dict()
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error resolving request {request_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error while resolving request")

@app.get("/api/knowledge")
async def get_knowledge():
    try:
        entries = get_all_knowledge()
        return [entry.to_dict() for entry in entries]
    except Exception as e:
        logger.error(f"Error fetching knowledge entries: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error while fetching knowledge base")

@app.get("/api/knowledge/{entry_id}")
async def get_knowledge_by_id(entry_id: str):
    try:
        entry = get_knowledge_entry(entry_id)
        if not entry:
            raise HTTPException(status_code=404, detail="Knowledge entry not found")
        return entry.to_dict()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching knowledge entry {entry_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error while fetching knowledge entry")

@app.post("/api/knowledge")
async def create_knowledge(data: KnowledgeEntryCreate):
    try:
        entry = add_knowledge(
            question=data.question,
            answer=data.answer,
            context=data.context,
        )
        return entry.to_dict()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error creating knowledge entry: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error while creating knowledge entry")

@app.get("/api/appointments")
async def get_appointments(
    status: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
):
    from datetime import datetime
    try:
        date_from_dt = datetime.fromisoformat(date_from) if date_from else None
        date_to_dt = datetime.fromisoformat(date_to) if date_to else None
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use ISO format (YYYY-MM-DD).")
    try:
        appointments = get_all_appointments(
            status=status,
            date_from=date_from_dt,
            date_to=date_to_dt,
        )
        return [apt.to_dict() for apt in appointments]
    except Exception as e:
        logger.error(f"Error fetching appointments: {e}")
        return []

@app.get("/api/appointments/upcoming")
async def get_upcoming_appts(days: int = 7):
    try:
        appointments = get_upcoming_appointments(days=days)
        return [apt.to_dict() for apt in appointments]
    except Exception as e:
        logger.error(f"Error fetching upcoming appointments: {e}")
        return []

@app.get("/api/appointments/{appointment_id}")
async def get_appointment_by_id(appointment_id: str):
    appointment = get_appointment(appointment_id)
    if not appointment:
        raise HTTPException(status_code=404, detail="Appointment not found")
    return appointment.to_dict()

@app.post("/api/appointments")
async def create_appt(data: AppointmentCreate):
    from datetime import datetime
    try:
        appointment_date = datetime.fromisoformat(data.appointment_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid appointment_date format. Use ISO format.")
    appointment = create_appointment(
        customer_name=data.customer_name,
        service=data.service,
        appointment_date=appointment_date,
        appointment_time=data.appointment_time,
        customer_phone=data.customer_phone,
        duration_minutes=data.duration_minutes,
        notes=data.notes,
        customer_session_id=data.customer_session_id,
    )
    return appointment.to_dict()

@app.put("/api/appointments/{appointment_id}")
async def update_appt(appointment_id: str, data: AppointmentUpdate):
    from datetime import datetime
    appointment_date = None
    if data.appointment_date:
        try:
            appointment_date = datetime.fromisoformat(data.appointment_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid appointment_date format. Use ISO format.")
    appointment = update_appointment(
        appointment_id=appointment_id,
        customer_name=data.customer_name,
        service=data.service,
        appointment_date=appointment_date,
        appointment_time=data.appointment_time,
        customer_phone=data.customer_phone,
        duration_minutes=data.duration_minutes,
        notes=data.notes,
        status=data.status,
    )
    if not appointment:
        raise HTTPException(status_code=404, detail="Appointment not found")
    return appointment.to_dict()

@app.post("/api/appointments/{appointment_id}/cancel")
async def cancel_appt(appointment_id: str):
    appointment = cancel_appointment(appointment_id)
    if not appointment:
        raise HTTPException(status_code=404, detail="Appointment not found")
    return appointment.to_dict()

@app.post("/api/appointments/{appointment_id}/complete")
async def complete_appt(appointment_id: str):
    appointment = complete_appointment(appointment_id)
    if not appointment:
        raise HTTPException(status_code=404, detail="Appointment not found")
    return appointment.to_dict()

@app.delete("/api/appointments/{appointment_id}")
async def delete_appt(appointment_id: str):
    success = delete_appointment(appointment_id)
    if not success:
        raise HTTPException(status_code=404, detail="Appointment not found")
    return {"message": "Appointment deleted successfully"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
