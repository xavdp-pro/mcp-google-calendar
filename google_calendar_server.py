#!/usr/bin/env python3
"""
MCP Server for Google Calendar
Handles Google Calendar operations with MariaDB persistence and Qdrant RAG indexing.
"""

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta
import sys

# Add backend to path for imports
backend_path = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(backend_path))

# MCP SDK
try:
    from mcp.server import Server
    from mcp.types import Tool, TextContent
except ImportError:
    logging.warning("MCP SDK not available, running in standalone mode")
    Server = None
    Tool = None
    TextContent = None

# Google Calendar API
try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    GOOGLE_API_AVAILABLE = True
except ImportError:
    GOOGLE_API_AVAILABLE = False
    logging.warning("Google Calendar API not available")

# Database and RAG
try:
    from database.connection import SessionLocal, get_db_context
    from database.models.calendar_event import CalendarEvent
    from agents.memory import qdrant_memory, embedding_service
    DB_AVAILABLE = True
except ImportError as e:
    logging.warning(f"Database/RAG not available: {e}")
    DB_AVAILABLE = False

# Utils
from dotenv import load_dotenv
import pytz

# Import utils from same directory
utils_path = Path(__file__).parent
sys.path.insert(0, str(utils_path))
try:
    from utils import (
        parse_natural_language_date,
        detect_conflicts,
        find_free_time_slots,
        format_event_summary,
        convert_timezone
    )
except ImportError:
    # Fallback if utils not found
    logger.warning("utils.py not found, some features may not work")
    parse_natural_language_date = None
    detect_conflicts = None
    find_free_time_slots = None
    format_event_summary = None
    convert_timezone = None

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("google-calendar-mcp")

# Initialize MCP server
if Server:
    app = Server("google-calendar")
else:
    app = None

# Load environment variables
env_path = Path(__file__).parent / ".env"
if env_path.exists():
    load_dotenv(env_path)
else:
    load_dotenv()

# Google Calendar configuration
SCOPES = ['https://www.googleapis.com/auth/calendar']
GOOGLE_CREDENTIALS_PATH = os.getenv('GOOGLE_APPLICATION_CREDENTIALS', 'credentials.json')
CALENDAR_ID = os.getenv('CALENDAR_ID', 'primary')
TOKEN_PATH = Path(__file__).parent / 'token.json'


# ============================================================================
# Google Calendar Service Functions
# ============================================================================

def get_google_service():
    """Get authenticated Google Calendar service."""
    if not GOOGLE_API_AVAILABLE:
        return None
    
    creds = None
    
    # Load existing token
    if TOKEN_PATH.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
        except Exception as e:
            logger.warning(f"Error loading token: {e}")
    
    # Refresh or get new credentials
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception:
                creds = None
        
        if not creds:
            cred_file = Path(GOOGLE_CREDENTIALS_PATH)
            if not cred_file.exists():
                logger.error(f"Google credentials file not found: {cred_file}")
                return None
            
            try:
                flow = InstalledAppFlow.from_client_secrets_file(str(cred_file), SCOPES)
                creds = flow.run_local_server(port=0)
            except Exception as e:
                logger.error(f"Error during OAuth flow: {e}")
                return None
        
        # Save credentials
        try:
            with open(TOKEN_PATH, 'w') as token:
                token.write(creds.to_json())
        except Exception as e:
            logger.warning(f"Error saving token: {e}")
    
    try:
        service = build('calendar', 'v3', credentials=creds)
        return service
    except Exception as e:
        logger.error(f"Error building Calendar service: {e}")
        return None


async def list_calendar_events(
    calendar_id: str = None,
    time_min: Optional[str] = None,
    time_max: Optional[str] = None,
    max_results: int = 10,
    query: Optional[str] = None
) -> Dict[str, Any]:
    """
    List calendar events.
    
    Args:
        calendar_id: Calendar ID (default: primary)
        time_min: Start time (ISO format or natural language)
        time_max: End time (ISO format or natural language)
        max_results: Maximum number of events
        query: Search query
    
    Returns:
        Dict with events list
    """
    if calendar_id is None:
        calendar_id = CALENDAR_ID
    
    service = get_google_service()
    if not service:
        return {
            "success": False,
            "error": "Google Calendar service not available. Check credentials."
        }
    
    try:
        # Parse time_min
        if time_min:
            if isinstance(time_min, str):
                if parse_natural_language_date:
                    parsed_min = parse_natural_language_date(time_min)
                    if parsed_min:
                        time_min = parsed_min.isoformat()
                    else:
                        time_min = datetime.utcnow().isoformat() + 'Z'
                else:
                    # Fallback to dateutil
                    try:
                        from dateutil import parser as date_parser
                        parsed_min = date_parser.parse(time_min)
                        time_min = parsed_min.isoformat()
                    except:
                        time_min = datetime.utcnow().isoformat() + 'Z'
            else:
                time_min = datetime.utcnow().isoformat() + 'Z'
        else:
            time_min = datetime.utcnow().isoformat() + 'Z'
        
        # Parse time_max
        if time_max:
            if isinstance(time_max, str):
                if parse_natural_language_date:
                    parsed_max = parse_natural_language_date(time_max)
                    if parsed_max:
                        time_max = parsed_max.isoformat()
                    else:
                        time_max = (datetime.utcnow() + timedelta(days=30)).isoformat() + 'Z'
                else:
                    # Fallback to dateutil
                    try:
                        from dateutil import parser as date_parser
                        parsed_max = date_parser.parse(time_max)
                        time_max = parsed_max.isoformat()
                    except:
                        time_max = (datetime.utcnow() + timedelta(days=30)).isoformat() + 'Z'
            else:
                time_max = (datetime.utcnow() + timedelta(days=30)).isoformat() + 'Z'
        else:
            time_max = (datetime.utcnow() + timedelta(days=30)).isoformat() + 'Z'
        
        # Build request
        request_params = {
            'calendarId': calendar_id,
            'timeMin': time_min,
            'timeMax': time_max,
            'maxResults': max_results,
            'singleEvents': True,
            'orderBy': 'startTime'
        }
        
        if query:
            request_params['q'] = query
        
        events_result = service.events().list(**request_params).execute()
        events = events_result.get('items', [])
        
        # Save to database
        if DB_AVAILABLE:
            try:
                with get_db_context() as db:
                    for event in events:
                        calendar_event = CalendarEvent(
                            google_event_id=event.get('id'),
                            summary=event.get('summary'),
                            description=event.get('description'),
                            start_time=_parse_google_time(event.get('start', {})),
                            end_time=_parse_google_time(event.get('end', {})),
                            location=event.get('location'),
                            attendees=event.get('attendees', []),
                            calendar_id=calendar_id,
                            action_type='listed',
                            event_metadata=event
                        )
                        # Check if exists, update or create
                        existing = db.query(CalendarEvent).filter(
                            CalendarEvent.google_event_id == event.get('id')
                        ).first()
                        if existing:
                            for key, value in calendar_event.__dict__.items():
                                if key != 'id' and not key.startswith('_'):
                                    setattr(existing, key, value)
                        else:
                            db.add(calendar_event)
            except Exception as e:
                logger.error(f"Error saving to database: {e}")
        
        # Index in Qdrant
        if DB_AVAILABLE:
            try:
                for event in events:
                    content = f"{event.get('summary', '')} {event.get('description', '')}"
                    if content.strip():
                        embedding = embedding_service.encode(content)
                        qdrant_memory.index_message(
                            message_id=hash(event.get('id', '')) % (10**9),  # Convert to int
                            content=content,
                            embedding=embedding,
                            room_id=0,  # Global collection
                            user_id=0,
                            username="google-calendar",
                            user_type="system",
                            message_type="calendar_event",
                            metadata={
                                "google_event_id": event.get('id'),
                                "calendar_id": calendar_id,
                                "start_time": str(_parse_google_time(event.get('start', {}))),
                                "end_time": str(_parse_google_time(event.get('end', {}))),
                                "location": event.get('location'),
                            }
                        )
            except Exception as e:
                logger.error(f"Error indexing in Qdrant: {e}")
        
        return {
            "success": True,
            "events": events,
            "count": len(events),
            "calendar_id": calendar_id
        }
    
    except HttpError as error:
        logger.error(f"Google Calendar API error: {error}")
        return {
            "success": False,
            "error": str(error)
        }
    except Exception as e:
        logger.error(f"Error listing events: {e}")
        return {
            "success": False,
            "error": str(e)
        }


async def create_calendar_event(
    summary: str,
    start_time: str,
    end_time: str,
    description: Optional[str] = None,
    location: Optional[str] = None,
    attendees: Optional[List[str]] = None,
    calendar_id: Optional[str] = None,
    timezone: str = "Europe/Paris",
    reminders: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Create a calendar event.
    
    Args:
        summary: Event title
        start_time: Start time (ISO format or natural language)
        end_time: End time (ISO format or natural language)
        description: Event description
        location: Event location
        attendees: List of attendee emails
        calendar_id: Calendar ID
        timezone: Timezone (default: Europe/Paris)
        reminders: Reminder configuration
    
    Returns:
        Dict with created event
    """
    if calendar_id is None:
        calendar_id = CALENDAR_ID
    
    service = get_google_service()
    if not service:
        return {
            "success": False,
            "error": "Google Calendar service not available. Check credentials."
        }
    
    try:
        # Parse start and end times
        # Use current system time with the specified timezone for accurate parsing
        if parse_natural_language_date:
            parsed_start = parse_natural_language_date(start_time, default_timezone=timezone)
            parsed_end = parse_natural_language_date(end_time, default_timezone=timezone)
        else:
            # Fallback to direct parsing
            try:
                from dateutil import parser as date_parser
                parsed_start = date_parser.parse(start_time)
                parsed_end = date_parser.parse(end_time)
            except:
                parsed_start = datetime.utcnow()
                parsed_end = parsed_start + timedelta(hours=1)
        
        if not parsed_start:
            parsed_start = datetime.utcnow()
        if not parsed_end:
            parsed_end = parsed_start + timedelta(hours=1)
        
        # Convert to timezone
        tz = pytz.timezone(timezone)
        if parsed_start.tzinfo is None:
            parsed_start = tz.localize(parsed_start)
        else:
            parsed_start = parsed_start.astimezone(tz)
        
        if parsed_end.tzinfo is None:
            parsed_end = tz.localize(parsed_end)
        else:
            parsed_end = parsed_end.astimezone(tz)
        
        # Check for conflicts
        conflicts = []
        if detect_conflicts:
            existing_events_result = await list_calendar_events(
                calendar_id=calendar_id,
                time_min=parsed_start.isoformat(),
                time_max=parsed_end.isoformat(),
                max_results=50
            )
            
            if existing_events_result.get("success"):
                conflicts = detect_conflicts(
                    parsed_start,
                    parsed_end,
                    existing_events_result.get("events", []),
                    calendar_id
                )
        
        # Build event body
        event_body = {
            'summary': summary,
            'start': {
                'dateTime': parsed_start.isoformat(),
                'timeZone': timezone,
            },
            'end': {
                'dateTime': parsed_end.isoformat(),
                'timeZone': timezone,
            },
        }
        
        if description:
            event_body['description'] = description
        if location:
            event_body['location'] = location
        if attendees:
            event_body['attendees'] = [{'email': email} for email in attendees]
        if reminders:
            event_body['reminders'] = reminders
        
        # Create event
        event = service.events().insert(calendarId=calendar_id, body=event_body).execute()
        
        # Save to database
        if DB_AVAILABLE:
            try:
                with get_db_context() as db:
                    calendar_event = CalendarEvent(
                        google_event_id=event.get('id'),
                        summary=event.get('summary'),
                        description=event.get('description'),
                        start_time=_parse_google_time(event.get('start', {})),
                        end_time=_parse_google_time(event.get('end', {})),
                        location=event.get('location'),
                        attendees=event.get('attendees', []),
                        calendar_id=calendar_id,
                        action_type='created',
                        event_metadata=event
                    )
                    db.add(calendar_event)
            except Exception as e:
                logger.error(f"Error saving to database: {e}")
        
        # Index in Qdrant
        if DB_AVAILABLE:
            try:
                content = f"{summary} {description or ''}"
                if content.strip():
                    embedding = embedding_service.encode(content)
                    qdrant_memory.index_message(
                        message_id=hash(event.get('id', '')) % (10**9),
                        content=content,
                        embedding=embedding,
                        room_id=0,
                        user_id=0,
                        username="google-calendar",
                        user_type="system",
                        message_type="calendar_event",
                        metadata={
                            "google_event_id": event.get('id'),
                            "calendar_id": calendar_id,
                            "action_type": "created",
                            "start_time": str(_parse_google_time(event.get('start', {}))),
                            "end_time": str(_parse_google_time(event.get('end', {}))),
                            "location": location,
                        }
                    )
            except Exception as e:
                logger.error(f"Error indexing in Qdrant: {e}")
        
        result = {
            "success": True,
            "event": event,
            "html_link": event.get('htmlLink'),
            "conflicts": conflicts
        }
        
        if conflicts:
            result["warning"] = f"⚠️ {len(conflicts)} conflicting event(s) detected"
        
        return result
    
    except HttpError as error:
        logger.error(f"Google Calendar API error: {error}")
        return {
            "success": False,
            "error": str(error)
        }
    except Exception as e:
        logger.error(f"Error creating event: {e}")
        return {
            "success": False,
            "error": str(e)
        }


async def update_calendar_event(
    event_id: str,
    summary: Optional[str] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    description: Optional[str] = None,
    location: Optional[str] = None,
    attendees: Optional[List[str]] = None,
    calendar_id: Optional[str] = None
) -> Dict[str, Any]:
    """Update a calendar event."""
    if calendar_id is None:
        calendar_id = CALENDAR_ID
    
    service = get_google_service()
    if not service:
        return {
            "success": False,
            "error": "Google Calendar service not available."
        }
    
    try:
        # Get existing event
        event = service.events().get(calendarId=calendar_id, eventId=event_id).execute()
        
        # Update fields
        if summary:
            event['summary'] = summary
        if description is not None:
            event['description'] = description
        if location is not None:
            event['location'] = location
        if attendees is not None:
            event['attendees'] = [{'email': email} for email in attendees]
        
        if start_time:
            # Get timezone from existing event or default
            tz_name = event.get('start', {}).get('timeZone', 'Europe/Paris')
            if parse_natural_language_date:
                parsed_start = parse_natural_language_date(start_time, default_timezone=tz_name)
            else:
                try:
                    from dateutil import parser as date_parser
                    parsed_start = date_parser.parse(start_time)
                except:
                    parsed_start = None
            if parsed_start:
                # Always specify timezone explicitly to avoid confusion
                # If date has timezone, use it; otherwise default to Europe/Paris
                if not parsed_start.tzinfo:
                    # No timezone in date, use existing event timezone or default to Europe/Paris
                    tz_name = event.get('start', {}).get('timeZone', 'Europe/Paris')
                    # Localize the naive datetime to the timezone
                    import pytz
                    tz = pytz.timezone(tz_name)
                    parsed_start = tz.localize(parsed_start)
                
                # Extract timezone name from the datetime
                if hasattr(parsed_start.tzinfo, 'zone'):
                    tz_name = parsed_start.tzinfo.zone
                else:
                    # Fallback: determine timezone from offset
                    offset_hours = parsed_start.utcoffset().total_seconds() / 3600
                    if offset_hours == 1:
                        tz_name = 'Europe/Paris'
                    else:
                        tz_name = event.get('start', {}).get('timeZone', 'Europe/Paris')
                
                event['start']['dateTime'] = parsed_start.isoformat()
                event['start']['timeZone'] = tz_name
        
        if end_time:
            # Get timezone from existing event or default
            tz_name = event.get('end', {}).get('timeZone', 'Europe/Paris')
            if parse_natural_language_date:
                parsed_end = parse_natural_language_date(end_time, default_timezone=tz_name)
            else:
                try:
                    from dateutil import parser as date_parser
                    parsed_end = date_parser.parse(end_time)
                except:
                    parsed_end = None
            if parsed_end:
                # Always specify timezone explicitly to avoid confusion
                # If date has timezone, use it; otherwise default to Europe/Paris
                if not parsed_end.tzinfo:
                    # No timezone in date, use existing event timezone or default to Europe/Paris
                    tz_name = event.get('end', {}).get('timeZone', 'Europe/Paris')
                    # Localize the naive datetime to the timezone
                    import pytz
                    tz = pytz.timezone(tz_name)
                    parsed_end = tz.localize(parsed_end)
                
                # Extract timezone name from the datetime
                if hasattr(parsed_end.tzinfo, 'zone'):
                    tz_name = parsed_end.tzinfo.zone
                else:
                    # Fallback: determine timezone from offset
                    offset_hours = parsed_end.utcoffset().total_seconds() / 3600
                    if offset_hours == 1:
                        tz_name = 'Europe/Paris'
                    else:
                        tz_name = event.get('end', {}).get('timeZone', 'Europe/Paris')
                
                event['end']['dateTime'] = parsed_end.isoformat()
                event['end']['timeZone'] = tz_name
        
        # Update event
        updated_event = service.events().update(
            calendarId=calendar_id,
            eventId=event_id,
            body=event
        ).execute()
        
        # Save to database
        if DB_AVAILABLE:
            try:
                with get_db_context() as db:
                    calendar_event = CalendarEvent(
                        google_event_id=updated_event.get('id'),
                        summary=updated_event.get('summary'),
                        description=updated_event.get('description'),
                        start_time=_parse_google_time(updated_event.get('start', {})),
                        end_time=_parse_google_time(updated_event.get('end', {})),
                        location=updated_event.get('location'),
                        attendees=updated_event.get('attendees', []),
                        calendar_id=calendar_id,
                        action_type='updated',
                        event_metadata=updated_event
                    )
                    # Update or create
                    existing = db.query(CalendarEvent).filter(
                        CalendarEvent.google_event_id == updated_event.get('id')
                    ).first()
                    if existing:
                        for key, value in calendar_event.__dict__.items():
                            if key != 'id' and not key.startswith('_'):
                                setattr(existing, key, value)
                    else:
                        db.add(calendar_event)
            except Exception as e:
                logger.error(f"Error saving to database: {e}")
        
        # Update in Qdrant
        if DB_AVAILABLE:
            try:
                content = f"{updated_event.get('summary', '')} {updated_event.get('description', '')}"
                if content.strip():
                    embedding = embedding_service.encode(content)
                    qdrant_memory.index_message(
                        message_id=hash(updated_event.get('id', '')) % (10**9),
                        content=content,
                        embedding=embedding,
                        room_id=0,
                        user_id=0,
                        username="google-calendar",
                        user_type="system",
                        message_type="calendar_event",
                        metadata={
                            "google_event_id": updated_event.get('id'),
                            "calendar_id": calendar_id,
                            "action_type": "updated",
                            "start_time": str(_parse_google_time(updated_event.get('start', {}))),
                            "end_time": str(_parse_google_time(updated_event.get('end', {}))),
                        }
                    )
            except Exception as e:
                logger.error(f"Error indexing in Qdrant: {e}")
        
        return {
            "success": True,
            "event": updated_event,
            "html_link": updated_event.get('htmlLink')
        }
    
    except HttpError as error:
        logger.error(f"Google Calendar API error: {error}")
        return {
            "success": False,
            "error": str(error)
        }
    except Exception as e:
        logger.error(f"Error updating event: {e}")
        return {
            "success": False,
            "error": str(e)
        }


async def delete_calendar_event(
    event_id: str,
    calendar_id: Optional[str] = None
) -> Dict[str, Any]:
    """Delete a calendar event."""
    if calendar_id is None:
        calendar_id = CALENDAR_ID
    
    service = get_google_service()
    if not service:
        return {
            "success": False,
            "error": "Google Calendar service not available."
        }
    
    try:
        service.events().delete(calendarId=calendar_id, eventId=event_id).execute()
        
        # Save to database
        if DB_AVAILABLE:
            try:
                with get_db_context() as db:
                    calendar_event = CalendarEvent(
                        google_event_id=event_id,
                        calendar_id=calendar_id,
                        action_type='deleted',
                        event_metadata={"deleted_at": datetime.utcnow().isoformat()}
                    )
                    db.add(calendar_event)
            except Exception as e:
                logger.error(f"Error saving to database: {e}")
        
        return {
            "success": True,
            "message": f"Event {event_id} deleted"
        }
    
    except HttpError as error:
        logger.error(f"Google Calendar API error: {error}")
        return {
            "success": False,
            "error": str(error)
        }
    except Exception as e:
        logger.error(f"Error deleting event: {e}")
        return {
            "success": False,
            "error": str(e)
        }


async def get_calendar_info(calendar_id: Optional[str] = None) -> Dict[str, Any]:
    """Get calendar information."""
    if calendar_id is None:
        calendar_id = CALENDAR_ID
    
    service = get_google_service()
    if not service:
        return {
            "success": False,
            "error": "Google Calendar service not available."
        }
    
    try:
        calendar = service.calendars().get(calendarId=calendar_id).execute()
        
        # Get upcoming events count
        time_min = datetime.utcnow().isoformat() + 'Z'
        events_result = service.events().list(
            calendarId=calendar_id,
            timeMin=time_min,
            maxResults=1,
            singleEvents=True,
            orderBy='startTime'
        ).execute()
        
        return {
            "success": True,
            "calendar": calendar,
            "upcoming_events_count": events_result.get('items', []).__len__()
        }
    
    except HttpError as error:
        logger.error(f"Google Calendar API error: {error}")
        return {
            "success": False,
            "error": str(error)
        }
    except Exception as e:
        logger.error(f"Error getting calendar info: {e}")
        return {
            "success": False,
            "error": str(e)
        }


def _parse_google_time(time_dict: Dict[str, Any]) -> Optional[datetime]:
    """Parse Google Calendar time dictionary to datetime."""
    if not time_dict:
        return None
    
    date_time_str = time_dict.get('dateTime')
    date_str = time_dict.get('date')
    timezone = time_dict.get('timeZone', 'UTC')
    
    if date_time_str:
        try:
            from dateutil import parser as date_parser
            dt = date_parser.parse(date_time_str)
            if timezone and timezone != 'UTC':
                tz = pytz.timezone(timezone)
                if dt.tzinfo is None:
                    dt = tz.localize(dt)
                else:
                    dt = dt.astimezone(tz)
            return dt
        except Exception:
            pass
    
    if date_str:
        try:
            dt = datetime.strptime(date_str, '%Y-%m-%d')
            if timezone and timezone != 'UTC':
                tz = pytz.timezone(timezone)
                dt = tz.localize(dt)
            return dt
        except Exception:
            pass
    
    return None


# ============================================================================
# MCP Tool Definitions
# ============================================================================

if Tool:
    TOOLS = [
        Tool(
            name="list_calendar_events",
            description="List calendar events. Supports natural language dates like 'tomorrow', 'next Monday', 'in 2 weeks'.",
            inputSchema={
                "type": "object",
                "properties": {
                    "calendar_id": {
                        "type": "string",
                        "description": "Calendar ID (default: primary)",
                        "default": "primary"
                    },
                    "time_min": {
                        "type": "string",
                        "description": "Start time (ISO format or natural language like 'tomorrow', 'next Monday')"
                    },
                    "time_max": {
                        "type": "string",
                        "description": "End time (ISO format or natural language)"
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum number of events to return",
                        "default": 10
                    },
                    "query": {
                        "type": "string",
                        "description": "Search query to filter events"
                    }
                }
            }
        ),
        Tool(
            name="create_calendar_event",
            description="Create a calendar event. Automatically detects conflicts and suggests alternatives.",
            inputSchema={
                "type": "object",
                "properties": {
                    "summary": {
                        "type": "string",
                        "description": "Event title"
                    },
                    "start_time": {
                        "type": "string",
                        "description": "Start time (ISO format or natural language like 'tomorrow at 14h', 'next Monday 10:00')"
                    },
                    "end_time": {
                        "type": "string",
                        "description": "End time (ISO format or natural language)"
                    },
                    "description": {
                        "type": "string",
                        "description": "Event description"
                    },
                    "location": {
                        "type": "string",
                        "description": "Event location"
                    },
                    "attendees": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of attendee email addresses"
                    },
                    "calendar_id": {
                        "type": "string",
                        "description": "Calendar ID (default: primary)",
                        "default": "primary"
                    },
                    "timezone": {
                        "type": "string",
                        "description": "Timezone (default: Europe/Paris)",
                        "default": "Europe/Paris"
                    }
                },
                "required": ["summary", "start_time", "end_time"]
            }
        ),
        Tool(
            name="update_calendar_event",
            description="Update an existing calendar event",
            inputSchema={
                "type": "object",
                "properties": {
                    "event_id": {
                        "type": "string",
                        "description": "Google Calendar event ID"
                    },
                    "summary": {
                        "type": "string",
                        "description": "New event title"
                    },
                    "start_time": {
                        "type": "string",
                        "description": "New start time (ISO or natural language)"
                    },
                    "end_time": {
                        "type": "string",
                        "description": "New end time (ISO or natural language)"
                    },
                    "description": {
                        "type": "string",
                        "description": "New description"
                    },
                    "location": {
                        "type": "string",
                        "description": "New location"
                    },
                    "attendees": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "New list of attendee emails"
                    },
                    "calendar_id": {
                        "type": "string",
                        "description": "Calendar ID (default: primary)",
                        "default": "primary"
                    }
                },
                "required": ["event_id"]
            }
        ),
        Tool(
            name="delete_calendar_event",
            description="Delete a calendar event",
            inputSchema={
                "type": "object",
                "properties": {
                    "event_id": {
                        "type": "string",
                        "description": "Google Calendar event ID"
                    },
                    "calendar_id": {
                        "type": "string",
                        "description": "Calendar ID (default: primary)",
                        "default": "primary"
                    }
                },
                "required": ["event_id"]
            }
        ),
        Tool(
            name="get_calendar_info",
            description="Get information about a calendar",
            inputSchema={
                "type": "object",
                "properties": {
                    "calendar_id": {
                        "type": "string",
                        "description": "Calendar ID (default: primary)",
                        "default": "primary"
                    }
                }
            }
        )
    ]
else:
    TOOLS = []


# ============================================================================
# MCP Server Handlers
# ============================================================================

if app:
    @app.list_tools()
    async def list_tools() -> List[Tool]:
        """List available tools"""
        return TOOLS

    @app.call_tool()
    async def call_tool(name: str, arguments: Dict[str, Any]) -> List[TextContent]:
        """Handle tool calls"""
        try:
            if name == "list_calendar_events":
                result = await list_calendar_events(
                    calendar_id=arguments.get("calendar_id"),
                    time_min=arguments.get("time_min"),
                    time_max=arguments.get("time_max"),
                    max_results=arguments.get("max_results", 10),
                    query=arguments.get("query")
                )
                
                if result["success"]:
                    events = result.get("events", [])
                    response = f"📅 Found {len(events)} event(s) in calendar '{result['calendar_id']}':\n\n"
                    for event in events:
                        if format_event_summary:
                            response += format_event_summary(event) + "\n\n"
                        else:
                            response += f"- {event.get('summary', 'Sans titre')} ({event.get('start', {}).get('dateTime', 'N/A')})\n\n"
                else:
                    response = f"❌ Error: {result.get('error', 'Unknown error')}"
                
                return [TextContent(type="text", text=response)]

            elif name == "create_calendar_event":
                result = await create_calendar_event(
                    summary=arguments["summary"],
                    start_time=arguments["start_time"],
                    end_time=arguments["end_time"],
                    description=arguments.get("description"),
                    location=arguments.get("location"),
                    attendees=arguments.get("attendees"),
                    calendar_id=arguments.get("calendar_id"),
                    timezone=arguments.get("timezone", "Europe/Paris")
                )
                
                if result["success"]:
                    event = result["event"]
                    response = f"✅ Event created successfully!\n\n"
                    if format_event_summary:
                        response += format_event_summary(event) + "\n\n"
                    else:
                        response += f"📅 {event.get('summary', 'Sans titre')}\n"
                        response += f"⏰ {event.get('start', {}).get('dateTime', 'N/A')}\n\n"
                    response += f"🔗 Link: {result.get('html_link', 'N/A')}\n"
                    if result.get("conflicts"):
                        response += f"\n⚠️ {len(result['conflicts'])} conflicting event(s) detected"
                else:
                    response = f"❌ Error: {result.get('error', 'Unknown error')}"
                
                return [TextContent(type="text", text=response)]

            elif name == "update_calendar_event":
                result = await update_calendar_event(
                    event_id=arguments["event_id"],
                    summary=arguments.get("summary"),
                    start_time=arguments.get("start_time"),
                    end_time=arguments.get("end_time"),
                    description=arguments.get("description"),
                    location=arguments.get("location"),
                    attendees=arguments.get("attendees"),
                    calendar_id=arguments.get("calendar_id")
                )
                
                if result["success"]:
                    event = result["event"]
                    response = f"✅ Event updated successfully!\n\n"
                    if format_event_summary:
                        response += format_event_summary(event) + "\n\n"
                    else:
                        response += f"📅 {event.get('summary', 'Sans titre')}\n"
                        response += f"⏰ {event.get('start', {}).get('dateTime', 'N/A')}\n\n"
                    response += f"🔗 Link: {result.get('html_link', 'N/A')}"
                else:
                    response = f"❌ Error: {result.get('error', 'Unknown error')}"
                
                return [TextContent(type="text", text=response)]

            elif name == "delete_calendar_event":
                result = await delete_calendar_event(
                    event_id=arguments["event_id"],
                    calendar_id=arguments.get("calendar_id")
                )
                
                if result["success"]:
                    response = f"✅ {result.get('message', 'Event deleted')}"
                else:
                    response = f"❌ Error: {result.get('error', 'Unknown error')}"
                
                return [TextContent(type="text", text=response)]

            elif name == "get_calendar_info":
                result = await get_calendar_info(
                    calendar_id=arguments.get("calendar_id")
                )
                
                if result["success"]:
                    calendar = result["calendar"]
                    response = f"📅 Calendar Information\n\n"
                    response += f"Name: {calendar.get('summary', 'N/A')}\n"
                    response += f"ID: {calendar.get('id', 'N/A')}\n"
                    response += f"Time Zone: {calendar.get('timeZone', 'N/A')}\n"
                    response += f"Description: {calendar.get('description', 'N/A')}\n"
                    response += f"Upcoming events: {result.get('upcoming_events_count', 0)}"
                else:
                    response = f"❌ Error: {result.get('error', 'Unknown error')}"
                
                return [TextContent(type="text", text=response)]

            else:
                return [TextContent(type="text", text=f"❌ Unknown tool: {name}")]

        except Exception as e:
            logger.error(f"Error calling tool {name}: {e}", exc_info=True)
            return [TextContent(type="text", text=f"❌ Error: {str(e)}")]


# ============================================================================
# Standalone Mode (for testing)
# ============================================================================

async def main():
    """Run MCP server"""
    if not app:
        logger.error("MCP SDK not available. Install with: pip install mcp")
        return

    logger.info("📅 Google Calendar MCP Server starting...")
    
    # Check Google API availability
    if not GOOGLE_API_AVAILABLE:
        logger.warning("⚠️ Google Calendar API not available")
    else:
        logger.info("✅ Google Calendar API available")
    
    # Check database availability
    if not DB_AVAILABLE:
        logger.warning("⚠️ Database/RAG not available - events won't be persisted")
    else:
        logger.info("✅ Database and Qdrant available")
    
    # Start server
    from mcp.server.stdio import stdio_server

    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            app.create_initialization_options()
        )


if __name__ == "__main__":
    asyncio.run(main())

