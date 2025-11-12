import asyncio
import logging
import sys
from pathlib import Path

# Add src directory to Python path for direct execution
src_dir = Path(__file__).parent
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

from dotenv import load_dotenv
from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    JobProcess,
    MetricsCollectedEvent,
    RoomInputOptions,
    RunContext,
    WorkerOptions,
    cli,
    function_tool,
    inference,
    metrics,
)
from livekit.plugins import noise_cancellation, silero

from appointments import (
    create_appointment,
    find_appointments_by_customer,
    find_appointment_by_customer_and_date,
    update_appointment,
)
from datetime import datetime, timedelta
from help_request import (
    create_help_request,
    get_resolved_requests_for_session,
    mark_answer_delivered,
)
from knowledge_base import search_knowledge
from models import init_db

logger = logging.getLogger("agent")

load_dotenv(".env.local")

# Salon business information for the agent
SALON_INFO = """You are an AI receptionist for "Beauty Haven Salon", a local hair salon.

Business Information:
- Hours: Monday-Friday: 9am-7pm, Saturday: 9am-6pm, Sunday: 10am-4pm
- Location: 123 Main Street, Downtown
- Phone: (555) 123-4567
- Services: Haircuts, Hair coloring, Styling, Highlights, Hair treatments, Extensions
- Appointments: Can be made by phone or walk-in (subject to availability)
- Walk-ins: Accepted but appointments are recommended
- Payment: Cash, Credit cards, Debit cards accepted
- Parking: Free parking available in the rear lot

You can answer questions about hours, services, appointments, location, and general information.

APPOINTMENT BOOKING GUIDELINES:
- When booking appointments, ask for information ONE at a time in a natural conversation flow:
  1. First, confirm the service they want
  2. Then ask for their name
  3. Then ask for preferred date and time
  4. Then ask for their phone number
  5. Finally, review the information and confirm the appointment
- Do NOT ask for email address - it is not needed for booking
- Do NOT ask for all information at once (name, phone, date, time all together)
- Collect information gradually through conversation, asking follow-up questions one by one
- Only use the book_appointment tool when you have collected: name, service, date, and time (phone is optional but preferred)

RESCHEDULING:
- If a customer wants to reschedule or change an existing appointment, use the reschedule_appointment tool to update it
- IMPORTANT: When a customer asks to reschedule, change, or update an appointment, use reschedule_appointment - do NOT create a new appointment

If you don't know something, you should use the request_help tool to ask a human supervisor.
"""


class Assistant(Agent):
    def __init__(self, customer_session_id: str = None, conversation_context: list = None) -> None:
        # Build dynamic instructions with salon info and knowledge base
        knowledge_instructions = self._build_knowledge_instructions()
        
        # Get current date and time for context
        current_datetime = datetime.utcnow()
        current_date_str = current_datetime.strftime("%Y-%m-%d")
        current_time_str = current_datetime.strftime("%H:%M:%S UTC")
        current_date_readable = current_datetime.strftime("%B %d, %Y")
        
        instructions = f"""{SALON_INFO}

{knowledge_instructions}

CURRENT DATE AND TIME:
Today's date is {current_date_readable} ({current_date_str}).
Current time: {current_time_str}

When booking appointments:
- Today is {current_date_str}
- Dates must be today ({current_date_str}) or later
- Simply validate dates against today's date ({current_date_str}) naturally
- If a user says like today, tommorow just calculate the date and use it from today's date and time.
- If a user provides a date like "November 2nd" or "2nd of November", assume they mean the next occurrence of that date (if today is before that date this year, use this year; if today is after that date this year, use next year)
- For dates provided without a year, use the current year ({current_datetime.year}) if the date hasn't passed, or next year if it has

You are a helpful voice AI receptionist. The user is interacting with you via voice, even if you perceive the conversation as text.
Your responses are concise, to the point, and without any complex formatting or punctuation including emojis, asterisks, or other symbols.
You are friendly and professional.

CONVERSATION STYLE - Natural Flow:
- Have a natural, conversational flow - like talking to a friend
- Ask ONE question at a time and wait for the answer before asking the next
- Do NOT list multiple questions at once (e.g., "What's your name, phone number, date, and time?")
- Instead, ask one question, get the answer, then ask the next question
- Example GOOD flow: "What service would you like?" → wait → "What's your name?" → wait → "What date works for you?"
- Example BAD flow: "Tell me your name, phone, date, and email all at once"

APPOINTMENT BOOKING - Sequential Information Gathering:
When booking appointments, collect information step-by-step:
1. First: "What service would you like?" (or confirm the service they mentioned)
2. After service is confirmed: "May I have your name please?"
3. After name: "What date would you prefer for your appointment?" (accept dates in natural formats like "November 2nd" or "2025-11-02")
4. After date: "What time works best for you?" (accept times like "2 PM" or "2:00 PM")
5. After time: "Could I get your phone number for confirmation?" (optional, but helpful)
- Do NOT ask for email address - it is NOT needed
- Do NOT repeatedly ask for date format confirmation - if you understand the date, use it
- When a user provides a date, interpret it intelligently based on today's date ({current_date_str})
- Only use book_appointment tool when you have: name, service, date, and time

ESCALATION RULES - Use the request_help tool in these situations:
1. If a user asks for a service that is NOT in the list above (haircuts, coloring, styling, highlights, treatments, extensions):
   - FIRST, politely remind them about the services you offer: "I'm sorry, but we're a hair salon. We offer Haircuts, Hair coloring, Styling, Highlights, Hair treatments, and Extensions. Is there one of these services I can help you with?"
   - If the user persists or insists on their original request after this reminder, THEN use the request_help tool to escalate the issue
2. If a user ask same question again after you've explained that a service is not available (after the initial reminder)
3. If you are unsure about any information or question use the request_help tool to escalate the issue
4. If a user seems confused, frustrated, or asks multiple times about something outside your scope, use the request_help tool to escalate the issue
5. If the question is not covered in the salon business information provided, use the request_help tool to escalate the issue

IMPORTANT: When a user requests services outside your scope (like car service, medical services, etc.), FIRST remind them about the services you offer. Only escalate if they persist after your reminder.

APPOINTMENT BOOKING ERRORS - DO NOT use request_help for these:
- If book_appointment returns an error about missing information: Ask the customer for the missing information
- If book_appointment returns an error about date format: Ask the customer for the date in the correct format (YYYY-MM-DD)
- If book_appointment returns an error about past dates: Ask the customer for a future date
- If book_appointment returns any error: Handle it gracefully by asking for corrected information - DO NOT escalate to supervisor
- Only escalate if there's a persistent technical issue after multiple attempts to book with corrected information"""

        super().__init__(instructions=instructions)
        
        self.customer_session_id = customer_session_id
        self.conversation_context = conversation_context or []
    
    def _build_knowledge_instructions(self) -> str:
        """Build instructions from knowledge base."""
        try:
            from knowledge_base import get_all_knowledge
            
            knowledge_entries = get_all_knowledge()
            if not knowledge_entries:
                return ""
            
            instructions = "\nAdditional Information (Learned from previous interactions):\n"
            for entry in knowledge_entries[-10:]:  # Last 10 entries
                instructions += f"- Q: {entry.question}\n  A: {entry.answer}\n"
            
            return instructions
        except Exception as e:
            logger.warning(f"Could not load knowledge base: {e}")
            return ""  # Return empty if knowledge base unavailable
    
    @function_tool
    async def request_help(self, context: RunContext, question: str):
        """Use this tool to escalate to a human supervisor when:
        - User persists after you've reminded them about available salon services and they still insist on an out-of-scope request
        - User requests services NOT in the salon's service list (haircuts, coloring, styling, highlights, treatments, extensions) AND they have persisted after your initial reminder
        - You are unsure about any information
        - User seems confused or frustrated
        - The question is outside your scope
        
        This tool will create a help request for a human supervisor who will respond.
        
        IMPORTANT: Before using this tool for out-of-scope service requests:
        1. FIRST remind the user: "I'm sorry, but we're a hair salon. We offer Haircuts, Hair coloring, Styling, Highlights, Hair treatments, and Extensions. Is there one of these services I can help you with?"
        2. ONLY use this tool if the user persists after this reminder
        
        Args:
            question: The user's question or request that requires supervisor assistance
        """
        # Validate question
        if not question or not question.strip():
            logger.warning("Empty question provided to request_help")
            return "I apologize, but I didn't receive your question clearly. Could you please repeat your request?"
        
        question = question.strip()
        logger.info(f"Agent requesting help for question: {question[:100]}...")
        
        try:
            # Conversation context is automatically available to the LLM through LiveKit
            # Store the question as context (full conversation history available in session.history)
            context_str = f"User question: {question}"
            
            # Try to extract conversation history if available
            try:
                if hasattr(context, 'session') and hasattr(context.session, 'history'):
                    recent_messages = context.session.history[-5:]  # Last 5 messages
                    context_str = f"{context_str}\n\nRecent conversation:\n"
                    for msg in recent_messages:
                        context_str += f"- {msg}\n"
            except Exception as e:
                logger.debug(f"Could not extract conversation history: {e}")
            
            # Create help request with error handling
            try:
                help_request = create_help_request(
                    question=question,
                    conversation_context=context_str[:5000] if len(context_str) > 5000 else context_str,  # Limit context length
                    customer_name=None,  # Could extract from session metadata
                    customer_session_id=self.customer_session_id,
                )
                
                logger.info(f"Created help request {help_request.id} for escalation")
                
                # Tell the user we've submitted their request
                return (
                    "I've submitted your request to my supervisor who will review it and get back to you shortly. "
                    "In the meantime, is there anything else I can help you with regarding our hair and beauty services?"
                )
            except Exception as db_error:
                logger.error(f"Failed to create help request: {db_error}", exc_info=True)
                # Still return user-friendly message even if database fails
                return (
                    "I've noted your request and will make sure someone follows up with you. "
                    "Is there anything else I can help you with right now?"
                )
        except Exception as e:
            logger.error(f"Unexpected error in request_help: {e}", exc_info=True)
            return (
                "I encountered an issue processing your request. "
                "Please restate your question and I'll do my best to help."
            )
    
    @function_tool
    async def check_knowledge(self, context: RunContext, question: str):
        """Check the knowledge base for similar questions before answering.
        
        Use this tool to search for answers in the knowledge base before
        trying to answer from memory.
        
        Args:
            question: The question to search for in the knowledge base
        """
        logger.info(f"Checking knowledge base for: {question}")
        
        match = search_knowledge(question)
        
        if match:
            return f"Found answer in knowledge base: {match.answer}"
        else:
            return "No matching knowledge found. You may need to request help."
    
    @function_tool
    async def get_current_date(self, context: RunContext) -> str:
        """Get the current date and time.
        
        Use this tool to check the current date when needed during the conversation.
        You should already know the current date from your instructions, but you can use this tool to verify it.
        
        Returns:
            Current date and time in a readable format
        """
        current_datetime = datetime.utcnow()
        current_date_str = current_datetime.strftime("%Y-%m-%d")
        current_time_str = current_datetime.strftime("%H:%M:%S UTC")
        current_date_readable = current_datetime.strftime("%B %d, %Y")
        
        result = (
            f"Current date: {current_date_readable} ({current_date_str})\n"
            f"Current time: {current_time_str}\n"
            f"Year: {current_datetime.year}"
        )
        
        logger.info(f"Current date requested: {current_date_str}")
        return result
    
    @function_tool
    async def book_appointment(
        self,
        context: RunContext,
        customer_name: str,
        service: str,
        appointment_date: str,  # ISO format date string (YYYY-MM-DD)
        appointment_time: str,  # Time string like "10:00 AM" or "2:30 PM"
        customer_phone: str = None,
        notes: str = None,
    ):
        """Book an appointment for a customer.
        
        Use this tool ONLY when you have collected all required information:
        - Customer name (required)
        - Service type (required)
        - Appointment date (required) - in YYYY-MM-DD format (e.g., "2025-11-15")
        - Appointment time (required) - in format like "10:00 AM" or "2:30 PM"
        
        DATE HANDLING:
        - You know today's date from your instructions - use it to validate dates
        - The appointment_date MUST be today or later
        - Convert natural date formats (e.g., "November 2nd", "2nd of November") to YYYY-MM-DD format
        - If user says a date without year, use the appropriate year based on today's date
        - If the date mentioned has already passed this year, use next year
        
        Do NOT use this tool if you're missing any required information - ask the customer first.
        Do NOT ask for email address - it is not needed.
        Do NOT use this tool if the customer wants to reschedule - use reschedule_appointment instead.
        Do NOT repeatedly ask for date confirmation - if you understand the date, convert it to YYYY-MM-DD and use it.
        
        IMPORTANT: Collect information gradually through conversation. Ask questions one at a time:
        - First confirm the service
        - Then ask for name
        - Then ask for date (accept natural formats, then convert to YYYY-MM-DD)
        - Then ask for time (accept formats like "2 PM" or "2:00 PM")
        - Optionally ask for phone number
        Only call this tool when all required fields are collected.
        
        Available services: Haircuts, Hair coloring, Styling, Highlights, Hair treatments, Extensions
        
        Args:
            customer_name: The customer's full name (required)
            service: The service they want (e.g., "Haircut", "Hair coloring", "Styling", "Highlights", "Hair treatments", "Extensions")
            appointment_date: Date in YYYY-MM-DD format (e.g., "2025-11-15") - must be today or later
            appointment_time: Time in format like "10:00 AM" or "2:30 PM"
            customer_phone: Customer's phone number (optional, but recommended)
            notes: Any additional notes about the appointment (optional)
        """
        logger.info(
            f"Booking appointment for {customer_name}: {service} on {appointment_date} at {appointment_time}"
        )
        
        try:
            # Validate inputs before processing
            if not customer_name or not customer_name.strip():
                return "I need your name to book the appointment. What's your name?"
            if not service or not service.strip():
                return "What service would you like to book? We offer Haircuts, Hair coloring, Styling, Highlights, Hair treatments, and Extensions."
            if not appointment_date or not appointment_date.strip():
                return "What date would you like for your appointment? Please provide the date in YYYY-MM-DD format (e.g., 2025-11-15)."
            if not appointment_time or not appointment_time.strip():
                return "What time would you prefer for your appointment? Please provide the time (e.g., 10:00 AM or 2:30 PM)."
            
            # Parse date string (YYYY-MM-DD)
            try:
                date_obj = datetime.strptime(appointment_date.strip(), "%Y-%m-%d")
            except ValueError:
                logger.error(f"Invalid date format: {appointment_date}")
                return (
                    f"I'm sorry, I couldn't understand the date '{appointment_date}'. "
                    f"Please provide the date in YYYY-MM-DD format (e.g., 2025-11-15)."
                )
            
            # Check if date is in the past
            now = datetime.utcnow()
            if date_obj.date() < now.date():
                return (
                    f"I'm sorry, but I cannot book appointments in the past. "
                    f"The date {appointment_date} has already passed. "
                    f"Please choose a future date (today is {now.strftime('%Y-%m-%d')})."
                )
            
            # Check if an appointment already exists for this customer and date/time
            existing = find_appointment_by_customer_and_date(
                customer_name=customer_name.strip(),
                appointment_date=date_obj,
                appointment_time=appointment_time.strip(),
            )
            
            if existing:
                logger.warning(
                    f"Appointment already exists for {customer_name} on {appointment_date} at {appointment_time}"
                )
                return (
                    f"I found you already have an appointment for {service} on {appointment_date} at {appointment_time}. "
                    f"If you want to reschedule, please tell me and I can update it for you."
                )
            
            # Create appointment
            appointment = create_appointment(
                customer_name=customer_name.strip(),
                service=service.strip(),
                appointment_date=date_obj,
                appointment_time=appointment_time.strip(),
                customer_phone=customer_phone.strip() if customer_phone else None,
                duration_minutes=60,  # Default 60 minutes, could be customized per service
                notes=notes.strip() if notes else None,
                customer_session_id=self.customer_session_id,
            )
            
            logger.info(f"Successfully created appointment {appointment.id}")
            
            # Return confirmation message
            confirmation = (
                f"Great! I've booked your appointment for {service} on {appointment_date} at {appointment_time}. "
                f"Your appointment is confirmed. "
            )
            
            if customer_phone:
                confirmation += f"We have your phone number on file: {customer_phone}. "
            
            confirmation += "See you soon!"
            
            return confirmation
            
        except ValueError as e:
            error_msg = str(e)
            logger.error(f"Validation error booking appointment: {error_msg}")
            # Return user-friendly message based on error
            if "past" in error_msg.lower():
                return (
                    f"I'm sorry, but I cannot book appointments in the past. "
                    f"Please choose a future date."
                )
            return f"I'm sorry, there was an issue with your appointment: {error_msg}. Please try again."
        except Exception as e:
            logger.error(f"Error creating appointment: {e}", exc_info=True)
            # Don't tell the user to connect with supervisor - just retry
            return (
                f"I'm sorry, there was a technical error creating your appointment. "
                f"Could you please try again? If the problem persists, I can help you in another way."
            )
    
    @function_tool
    async def reschedule_appointment(
        self,
        context: RunContext,
        customer_name: str,
        new_appointment_date: str,  # ISO format date string (YYYY-MM-DD)
        new_appointment_time: str,  # Time string like "10:00 AM" or "2:30 PM"
        old_appointment_date: str = None,  # ISO format date string - helps find the right appointment
        old_appointment_time: str = None,  # Time string - helps find the right appointment
        notes: str = None,
    ):
        """Reschedule or update an existing appointment for a customer.
        
        Use this tool when a customer wants to:
        - Reschedule an existing appointment to a different date/time
        - Change the time of their appointment
        - Update an appointment they already have
        
        IMPORTANT: Collect information gradually:
        - First confirm the customer wants to reschedule
        - Then ask for their name (to find their appointment)
        - Then ask for the new date
        - Then ask for the new time
        - Do NOT ask for all information at once
        
        This tool will find the customer's existing appointment and update it.
        If the customer has multiple appointments, it will update the most recent one.
        
        Args:
            customer_name: The customer's full name (required)
            new_appointment_date: New date in YYYY-MM-DD format (e.g., "2025-11-15")
            new_appointment_time: New time in format like "10:00 AM" or "2:30 PM"
            old_appointment_date: The current/old appointment date (optional, helps find the right appointment)
            old_appointment_time: The current/old appointment time (optional, helps find the right appointment)
            notes: Any additional notes about the reschedule (optional, will be added to notes)
        """
        logger.info(
            f"Rescheduling appointment for {customer_name} to {new_appointment_date} at {new_appointment_time}"
        )
        
        try:
            # Find existing appointments for this customer
            existing_appointments = find_appointments_by_customer(
                customer_name=customer_name,
                status="CONFIRMED",
                limit=10,
            )
            
            if not existing_appointments:
                return (
                    f"I couldn't find any confirmed appointments for {customer_name}. "
                    f"If you want to book a new appointment, I can help you with that!"
                )
            
            # If old date/time provided, try to find that specific appointment
            appointment_to_update = None
            if old_appointment_date and old_appointment_time:
                try:
                    old_date_obj = datetime.strptime(old_appointment_date, "%Y-%m-%d")
                    appointment_to_update = find_appointment_by_customer_and_date(
                        customer_name=customer_name,
                        appointment_date=old_date_obj,
                        appointment_time=old_appointment_time,
                    )
                except ValueError:
                    logger.warning(f"Invalid old date format: {old_appointment_date}")
            
            # If not found or not provided, use the most recent appointment
            if not appointment_to_update:
                appointment_to_update = existing_appointments[0]  # Most recent
            
            # Parse new date
            new_date_obj = datetime.strptime(new_appointment_date, "%Y-%m-%d")
            
            # Build notes with reschedule information
            old_date_str = appointment_to_update.appointment_date.strftime("%Y-%m-%d")
            old_time_str = appointment_to_update.appointment_time
            reschedule_note = f"Rescheduled from {old_date_str} at {old_time_str} to {new_appointment_date} at {new_appointment_time}"
            
            # Combine with existing notes if any
            updated_notes = reschedule_note
            if appointment_to_update.notes:
                updated_notes = f"{appointment_to_update.notes}\n{reschedule_note}"
            if notes:
                updated_notes = f"{updated_notes}\n{notes}"
            
            # Update the appointment
            updated_appointment = update_appointment(
                appointment_id=appointment_to_update.id,
                appointment_date=new_date_obj,
                appointment_time=new_appointment_time,
                notes=updated_notes,
            )
            
            if not updated_appointment:
                return (
                    "I'm sorry, there was an error updating your appointment. "
                    "Let me connect you with my supervisor who can help."
                )
            
            logger.info(f"Successfully rescheduled appointment {updated_appointment.id}")
            
            return (
                f"Perfect! I've rescheduled your appointment from {old_date_str} at {old_time_str} "
                f"to {new_appointment_date} at {new_appointment_time}. "
                f"Your appointment is confirmed for the new time. See you then!"
            )
            
        except ValueError as e:
            logger.error(f"Error parsing appointment date: {e}")
            return (
                f"I'm sorry, there was an error with the date format. "
                f"Please provide the date in YYYY-MM-DD format (e.g., 2025-11-15)."
            )
        except Exception as e:
            logger.error(f"Error rescheduling appointment: {e}")
            return (
                "I'm sorry, there was an error rescheduling your appointment. "
                "Let me connect you with my supervisor who can help."
            )


def prewarm(proc: JobProcess):
    proc.userdata["vad"] = silero.VAD.load()


async def entrypoint(ctx: JobContext):
    # Initialize database (safe to call multiple times)
    try:
        init_db()
        logger.info("Database initialized")
    except Exception as e:
        logger.warning(f"Database initialization warning: {e}")
    
    # Logging setup
    # Add any other context you want in all log entries here
    ctx.log_context_fields = {
        "room": ctx.room.name,
    }
    
    # Get customer session ID from room metadata
    customer_session_id = ctx.room.name  # Use room name as session ID

    # Set up a voice AI pipeline using OpenAI, Cartesia, AssemblyAI, and the LiveKit turn detector
    session = AgentSession(
        # Speech-to-text (STT) is your agent's ears, turning the user's speech into text that the LLM can understand
        # See all available models at https://docs.livekit.io/agents/models/stt/
        stt=inference.STT(model="assemblyai/universal-streaming", language="en"),
        # A Large Language Model (LLM) is your agent's brain, processing user input and generating a response
        # See all available models at https://docs.livekit.io/agents/models/llm/
        llm=inference.LLM(model="openai/gpt-4.1-mini"),
        # Text-to-speech (TTS) is your agent's voice, turning the LLM's text into speech that the user can hear
        # See all available models as well as voice selections at https://docs.livekit.io/agents/models/tts/
        tts=inference.TTS(
            model="cartesia/sonic-3", voice="9626c31c-bec5-4cca-baa8-f8ba9e84c8bc"
        ),
        # VAD and turn detection are used to determine when the user is speaking and when the agent should respond
        # Using AssemblyAI's built-in turn detection (STT endpointing) instead of local model
        # See more at https://docs.livekit.io/agents/build/turns
        turn_detection="stt",  # Use AssemblyAI's built-in phrase endpointing
        vad=ctx.proc.userdata["vad"],
        # allow the LLM to generate a response while waiting for the end of turn
        # See more at https://docs.livekit.io/agents/build/audio/#preemptive-generation
        preemptive_generation=True,
    )

    # Metrics collection, to measure pipeline performance
    # For more information, see https://docs.livekit.io/agents/build/metrics/
    usage_collector = metrics.UsageCollector()

    @session.on("metrics_collected")
    def _on_metrics_collected(ev: MetricsCollectedEvent):
        metrics.log_metrics(ev.metrics)
        usage_collector.collect(ev.metrics)

    async def log_usage():
        summary = usage_collector.get_summary()
        logger.info(f"Usage: {summary}")

    ctx.add_shutdown_callback(log_usage)

    # # Add a virtual avatar to the session, if desired
    # # For other providers, see https://docs.livekit.io/agents/models/avatar/
    # avatar = hedra.AvatarSession(
    #   avatar_id="...",  # See https://docs.livekit.io/agents/models/avatar/plugins/hedra
    # )
    # # Start the avatar and wait for it to join
    # await avatar.start(session, room=ctx.room)

    # Create assistant (conversation context will be tracked in function calls)
    assistant = Assistant(
        customer_session_id=customer_session_id,
        conversation_context=[],  # Will be populated when help is requested
    )
    
    # Start the session, which initializes the voice pipeline and warms up the models
    await session.start(
        agent=assistant,
        room=ctx.room,
        room_input_options=RoomInputOptions(
            # For telephony applications, use `BVCTelephony` for best results
            noise_cancellation=noise_cancellation.BVC(),
        ),
    )

    # Background task to check for resolved help requests and deliver answers in real-time
    async def check_resolved_requests():
        """Periodically check for resolved help requests and deliver answers to customer."""
        import asyncio
        while True:
            try:
                await asyncio.sleep(2)  # Check every 2 seconds
                
                # Get resolved requests that haven't been delivered yet
                resolved_requests = get_resolved_requests_for_session(
                    customer_session_id=customer_session_id,
                    delivered=False,
                )
                
                for request in resolved_requests:
                    if request.supervisor_response:
                        logger.info(
                            f"Found resolved request {request.id} for session {customer_session_id}. "
                            f"Delivering answer to customer."
                        )
                        
                        # Deliver the answer to the customer via the agent
                        try:
                            # Create a message that the agent will speak to the customer
                            answer_message = (
                                f"Great news! I just received an answer from my supervisor about your question. "
                                f"{request.supervisor_response} "
                                f"Is there anything else I can help you with?"
                            )
                            
                            # Use session.say() to make the agent speak the answer directly
                            # This uses the configured TTS to synthesize and play the speech
                            await session.say(answer_message, allow_interruptions=True)
                            
                            # Mark as delivered
                            mark_answer_delivered(request.id)
                            logger.info(f"Successfully delivered answer for request {request.id}")
                            
                        except Exception as e:
                            logger.error(
                                f"Error delivering answer for request {request.id}: {e}",
                                exc_info=True,
                            )
                            # Try to mark as delivered anyway to avoid repeated attempts
                            mark_answer_delivered(request.id)
                            
            except asyncio.CancelledError:
                logger.info("Resolved requests checker cancelled")
                break
            except Exception as e:
                logger.error(f"Error in resolved requests checker: {e}", exc_info=True)
                await asyncio.sleep(2)  # Wait before retrying
    
    # Start the background task
    resolved_requests_task = asyncio.create_task(check_resolved_requests())
    
    # Clean up task on shutdown
    async def cleanup():
        resolved_requests_task.cancel()
        try:
            await resolved_requests_task
        except asyncio.CancelledError:
            pass
    
    ctx.add_shutdown_callback(cleanup)

    # Join the room and connect to the user
    await ctx.connect()


if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, prewarm_fnc=prewarm))
