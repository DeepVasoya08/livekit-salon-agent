# LiveKit Voice AI Salon Booking System

A voice AI assistant for "Beauty Haven Salon" that handles appointment bookings, customer inquiries, and escalates to human supervisors when needed.

## Project Components

- **Agent** (`agent-starter-python/`): LiveKit voice AI agent that interacts with customers
- **API** (`agent-starter-python/src/api.py`): FastAPI backend for appointments, help requests, and knowledge base
- **Supervisor UI** (`supervisor-ui/`): React dashboard for managing appointments and handling help requests
- **Agents Playground** (`agents-playground/`): Web frontend for testing the voice agent

## Quick Start

1. Set up environment variables in `agent-starter-python/.env.local`:

   ```
   LIVEKIT_URL=<your-livekit-url>
   LIVEKIT_API_KEY=<your-api-key>
   LIVEKIT_API_SECRET=<your-api-secret>
   ```

2. Start all services:
   ```powershell
   .\start-servers.ps1
   ```

This script will:

- Download required models
- Start the voice AI agent
- Start the FastAPI backend
- Start the agents playground (port 3000)
- Start the supervisor UI (check console for port)

## Architecture

```
┌─────────────────┐         ┌──────────────┐
│  Customer       │         │  Supervisor  │
│  (Voice)        │         │  (Web UI)    │
└────────┬────────┘         └──────┬───────┘
         │                         │
         │ LiveKit WebRTC          │ HTTP REST
         │                         │
    ┌────▼─────────────────────┐   │
    │  Voice AI Agent          │   │
    │  (LiveKit Agent)         │   │
    │  - STT (AssemblyAI)      │   │
    │  - LLM (OpenAI GPT-4)    │   │
    │  - TTS (Cartesia)         │   │
    └────┬─────────────────────┘   │
         │                         │
         │ Direct Python Calls     │
         │                         │
    ┌────▼─────────────────────────▼──────┐
    │  FastAPI Backend (Port 8000)        │
    │  - Appointments API                 │
    │  - Help Requests API                │
    │  - Knowledge Base API               │
    └────┬────────────────────────────────┘
         │
         │ SQLite
         │
    ┌────▼────────┐
    │  Database   │
    │  (SQLite)   │
    └─────────────┘
```

**Communication Flow:**

- **Voice Agent ↔ Backend**: Direct Python function calls (shared codebase)
- **Supervisor UI ↔ Backend**: HTTP REST API calls
- **Voice Agent ↔ Customer**: LiveKit WebRTC for real-time voice communication
- **Data Storage**: SQLite database for appointments, help requests, and knowledge base

## Key Features

- Voice-based appointment booking and rescheduling
- Knowledge base management
- Help request escalation to supervisors
- **Real-time answer delivery**: When supervisors resolve help requests, answers are automatically delivered to customers during their active call session
- Appointment management dashboard

## Real-time Issue Resolution

The system includes a background task that continuously monitors for resolved help requests and delivers supervisor answers to customers in real-time during their call:

- **Automatic Detection**: The agent checks every 2 seconds for resolved requests that haven't been delivered yet
- **Real-time Delivery**: When a supervisor resolves a request, the agent immediately speaks the answer to the customer using TTS
- **Seamless Integration**: Answers are delivered naturally during the conversation without interrupting the flow
- **Delivery Tracking**: Each answer is marked as delivered to prevent duplicate notifications

This ensures customers receive immediate responses from supervisors without needing to wait for the call to end or check external channels.
