"""
Utility functions for Google Calendar MCP server.
Includes date parsing, conflict detection, and timezone handling.
"""

import logging
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime, timedelta
import pytz
from dateutil import parser as date_parser
from dateutil.relativedelta import relativedelta

logger = logging.getLogger(__name__)


def parse_natural_language_date(date_str: str, reference_date: Optional[datetime] = None, default_timezone: str = "Europe/Paris") -> Optional[datetime]:
    """
    Parse natural language date strings into datetime objects.
    
    Examples:
        - "demain à 14h" -> tomorrow at 2 PM
        - "lundi prochain" -> next Monday
        - "dans 2 semaines" -> 2 weeks from now
        - "2024-12-25 10:00" -> specific date/time
        - "ce soir à 20h" -> tonight at 8 PM (or tomorrow if already past)
        - "minuit ce soir" -> midnight tonight (tomorrow 00:00 if evening, today 00:00 if morning)
    
    Args:
        date_str: Natural language date string
        reference_date: Reference date for relative dates (default: now in default_timezone)
        default_timezone: Default timezone for parsing (default: Europe/Paris)
    
    Returns:
        Parsed datetime or None if parsing fails
    """
    if reference_date is None:
        # Use current time in the specified timezone for accurate parsing
        tz = pytz.timezone(default_timezone)
        reference_date = datetime.now(tz)
    else:
        # Ensure reference_date has timezone info
        if reference_date.tzinfo is None:
            tz = pytz.timezone(default_timezone)
            reference_date = tz.localize(reference_date)
        else:
            # Convert to default_timezone for consistency
            tz = pytz.timezone(default_timezone)
            reference_date = reference_date.astimezone(tz)
    
    date_str_lower = date_str.lower().strip()
    
    try:
        # Try direct parsing first
        parsed = date_parser.parse(date_str, default=reference_date)
        return parsed
    except (ValueError, TypeError):
        pass
    
    # Handle French natural language
    now = reference_date
    today = now.date()
    current_hour = now.hour
    
    # Handle "ce soir" / "tonight" / "minuit ce soir"
    if "ce soir" in date_str_lower or "tonight" in date_str_lower:
        # Extract time from string
        time_match = _extract_time(date_str_lower)
        
        # If "minuit ce soir" or "00h00 ce soir" or "00:00 ce soir"
        if time_match and time_match[0] == 0 and time_match[1] == 0:
            # "Minuit ce soir" means the next midnight
            # If we're in the evening (after 18:00), it means tomorrow 00:00
            # If we're in the morning/day (before 18:00), it means today 00:00 (already passed, so tomorrow)
            # But actually, "minuit ce soir" always means the next midnight coming up
            # So if it's evening, it's tomorrow 00:00. If it's morning, it's also tomorrow 00:00 (since today 00:00 already passed)
            target_date = today + timedelta(days=1) if current_hour >= 12 else today + timedelta(days=1)
            result = datetime.combine(target_date, datetime.min.time().replace(hour=0, minute=0))
            return tz.localize(result)
        elif time_match:
            # Specific time "ce soir" (e.g., "20h ce soir")
            hour, minute = time_match
            # If the time requested is earlier than current time, it's tomorrow
            # If the time requested is later or equal, it's today (but if evening, it might be tomorrow if time already passed today)
            if hour < current_hour or (hour == current_hour and minute <= now.minute):
                # Time has passed today, so it's tomorrow
                target_date = today + timedelta(days=1)
            else:
                # Time is still today
                target_date = today
            result = datetime.combine(target_date, datetime.min.time().replace(hour=hour, minute=minute))
            return tz.localize(result)
        else:
            # "Ce soir" without specific time - default to 20:00
            # If it's already past 20:00 today, it's tomorrow 20:00
            if current_hour >= 20:
                target_date = today + timedelta(days=1)
            else:
                target_date = today
            result = datetime.combine(target_date, datetime.min.time().replace(hour=20, minute=0))
            return tz.localize(result)
    
    # Handle "minuit" alone (without "ce soir") - means the next midnight
    if "minuit" in date_str_lower and "ce soir" not in date_str_lower:
        # Check if there's a date context, otherwise it's the next midnight
        target_date = today + timedelta(days=1) if current_hour >= 12 else today + timedelta(days=1)
        result = datetime.combine(target_date, datetime.min.time().replace(hour=0, minute=0))
        return tz.localize(result)
    
    # Tomorrow
    if "demain" in date_str_lower:
        target_date = today + timedelta(days=1)
        time_match = _extract_time(date_str_lower)
        if time_match:
            hour, minute = time_match
            result = datetime.combine(target_date, datetime.min.time().replace(hour=hour, minute=minute))
            return result.replace(tzinfo=now.tzinfo)
        return datetime.combine(target_date, datetime.min.time()).replace(tzinfo=now.tzinfo)
    
    # Yesterday
    if "hier" in date_str_lower:
        target_date = today - timedelta(days=1)
        time_match = _extract_time(date_str_lower)
        if time_match:
            hour, minute = time_match
            result = datetime.combine(target_date, datetime.min.time().replace(hour=hour, minute=minute))
            return result.replace(tzinfo=now.tzinfo)
        return datetime.combine(target_date, datetime.min.time()).replace(tzinfo=now.tzinfo)
    
    # Next week/Monday/etc
    if "lundi prochain" in date_str_lower or "prochain lundi" in date_str_lower:
        days_ahead = 0 - today.weekday()  # Monday is 0
        if days_ahead <= 0:
            days_ahead += 7
        target_date = today + timedelta(days=days_ahead)
        time_match = _extract_time(date_str_lower)
        if time_match:
            hour, minute = time_match
            result = datetime.combine(target_date, datetime.min.time().replace(hour=hour, minute=minute))
            return result.replace(tzinfo=now.tzinfo)
        return datetime.combine(target_date, datetime.min.time()).replace(tzinfo=now.tzinfo)
    
    # "Dans X jours/semaines/mois"
    if "dans" in date_str_lower:
        if "jour" in date_str_lower or "jours" in date_str_lower:
            days = _extract_number(date_str_lower)
            if days:
                target_date = today + timedelta(days=days)
                time_match = _extract_time(date_str_lower)
                if time_match:
                    hour, minute = time_match
                    result = datetime.combine(target_date, datetime.min.time().replace(hour=hour, minute=minute))
                    return result.replace(tzinfo=now.tzinfo)
                return datetime.combine(target_date, datetime.min.time()).replace(tzinfo=now.tzinfo)
        elif "semaine" in date_str_lower or "semaines" in date_str_lower:
            weeks = _extract_number(date_str_lower)
            if weeks:
                target_date = today + timedelta(weeks=weeks)
                time_match = _extract_time(date_str_lower)
                if time_match:
                    hour, minute = time_match
                    result = datetime.combine(target_date, datetime.min.time().replace(hour=hour, minute=minute))
                    return result.replace(tzinfo=now.tzinfo)
                return datetime.combine(target_date, datetime.min.time()).replace(tzinfo=now.tzinfo)
        elif "mois" in date_str_lower:
            months = _extract_number(date_str_lower)
            if months:
                target_date = today + relativedelta(months=months)
                time_match = _extract_time(date_str_lower)
                if time_match:
                    hour, minute = time_match
                    result = datetime.combine(target_date, datetime.min.time().replace(hour=hour, minute=minute))
                    return result.replace(tzinfo=now.tzinfo)
                return datetime.combine(target_date, datetime.min.time()).replace(tzinfo=now.tzinfo)
    
    logger.warning(f"Could not parse date string: {date_str}")
    return None


def _extract_time(date_str: str) -> Optional[Tuple[int, int]]:
    """Extract time from date string (e.g., '14h', '14:30', '2pm')."""
    import re
    
    # Match "14h" or "14 h"
    match = re.search(r'(\d{1,2})\s*h', date_str)
    if match:
        hour = int(match.group(1))
        return (hour, 0)
    
    # Match "14:30" or "14h30"
    match = re.search(r'(\d{1,2})[:h](\d{2})', date_str)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2))
        return (hour, minute)
    
    # Match "2pm" or "14pm"
    match = re.search(r'(\d{1,2})\s*(am|pm)', date_str, re.IGNORECASE)
    if match:
        hour = int(match.group(1))
        is_pm = match.group(2).lower() == 'pm'
        if is_pm and hour < 12:
            hour += 12
        elif not is_pm and hour == 12:
            hour = 0
        return (hour, 0)
    
    return None


def _extract_number(text: str) -> Optional[int]:
    """Extract first number from text."""
    import re
    match = re.search(r'(\d+)', text)
    if match:
        return int(match.group(1))
    return None


def detect_conflicts(
    start_time: datetime,
    end_time: datetime,
    existing_events: List[Dict[str, Any]],
    calendar_id: str = "primary"
) -> List[Dict[str, Any]]:
    """
    Detect scheduling conflicts with existing events.
    
    Args:
        start_time: Start time of new event
        end_time: End time of new event
        existing_events: List of existing event dictionaries from Google Calendar
        calendar_id: Calendar ID (for filtering)
    
    Returns:
        List of conflicting events
    """
    conflicts = []
    
    for event in existing_events:
        if event.get('calendarId') != calendar_id:
            continue
        
        event_start = _parse_event_time(event.get('start', {}))
        event_end = _parse_event_time(event.get('end', {}))
        
        if event_start is None or event_end is None:
            continue
        
        # Check for overlap
        if not (end_time <= event_start or start_time >= event_end):
            conflicts.append({
                'event_id': event.get('id'),
                'summary': event.get('summary', 'Sans titre'),
                'start': event_start.isoformat(),
                'end': event_end.isoformat(),
            })
    
    return conflicts


def _parse_event_time(time_dict: Dict[str, Any]) -> Optional[datetime]:
    """Parse Google Calendar event time dictionary."""
    if not time_dict:
        return None
    
    date_time_str = time_dict.get('dateTime')
    date_str = time_dict.get('date')
    timezone = time_dict.get('timeZone', 'UTC')
    
    if date_time_str:
        try:
            dt = date_parser.parse(date_time_str)
            if timezone and timezone != 'UTC':
                tz = pytz.timezone(timezone)
                dt = dt.replace(tzinfo=tz)
            return dt
        except (ValueError, TypeError):
            pass
    
    if date_str:
        try:
            dt = datetime.strptime(date_str, '%Y-%m-%d')
            if timezone and timezone != 'UTC':
                tz = pytz.timezone(timezone)
                dt = tz.localize(dt)
            return dt
        except (ValueError, TypeError):
            pass
    
    return None


def find_free_time_slots(
    start_date: datetime,
    end_date: datetime,
    existing_events: List[Dict[str, Any]],
    duration_minutes: int = 60,
    calendar_id: str = "primary"
) -> List[Dict[str, Any]]:
    """
    Find free time slots between existing events.
    
    Args:
        start_date: Start of search period
        end_date: End of search period
        existing_events: List of existing events
        duration_minutes: Required duration in minutes
        calendar_id: Calendar ID to filter
    
    Returns:
        List of available time slots
    """
    # Filter events for this calendar
    relevant_events = [
        e for e in existing_events
        if e.get('calendarId') == calendar_id
    ]
    
    # Parse and sort events by start time
    parsed_events = []
    for event in relevant_events:
        event_start = _parse_event_time(event.get('start', {}))
        event_end = _parse_event_time(event.get('end', {}))
        if event_start and event_end:
            parsed_events.append((event_start, event_end))
    
    parsed_events.sort(key=lambda x: x[0])
    
    # Find gaps
    free_slots = []
    current_time = start_date
    
    for event_start, event_end in parsed_events:
        if current_time < event_start:
            gap_duration = (event_start - current_time).total_seconds() / 60
            if gap_duration >= duration_minutes:
                free_slots.append({
                    'start': current_time.isoformat(),
                    'end': event_start.isoformat(),
                    'duration_minutes': int(gap_duration)
                })
        current_time = max(current_time, event_end)
    
    # Check final gap
    if current_time < end_date:
        gap_duration = (end_date - current_time).total_seconds() / 60
        if gap_duration >= duration_minutes:
            free_slots.append({
                'start': current_time.isoformat(),
                'end': end_date.isoformat(),
                'duration_minutes': int(gap_duration)
            })
    
    return free_slots


def format_event_summary(event: Dict[str, Any]) -> str:
    """
    Format event for human-readable display.
    
    Args:
        event: Google Calendar event dictionary
    
    Returns:
        Formatted string
    """
    summary = event.get('summary', 'Sans titre')
    start = _parse_event_time(event.get('start', {}))
    end = _parse_event_time(event.get('end', {}))
    location = event.get('location', '')
    description = event.get('description', '')
    
    lines = [f"📅 {summary}"]
    
    if start:
        if end:
            duration = (end - start).total_seconds() / 60
            lines.append(f"⏰ {start.strftime('%Y-%m-%d %H:%M')} - {end.strftime('%H:%M')} ({int(duration)} min)")
        else:
            lines.append(f"⏰ {start.strftime('%Y-%m-%d %H:%M')}")
    
    if location:
        lines.append(f"📍 {location}")
    
    if description:
        desc_preview = description[:100] + "..." if len(description) > 100 else description
        lines.append(f"📝 {desc_preview}")
    
    attendees = event.get('attendees', [])
    if attendees:
        attendee_emails = [a.get('email', '') for a in attendees if a.get('email')]
        if attendee_emails:
            lines.append(f"👥 Participants: {', '.join(attendee_emails[:3])}")
            if len(attendee_emails) > 3:
                lines.append(f"   ... et {len(attendee_emails) - 3} autres")
    
    return "\n".join(lines)


def convert_timezone(dt: datetime, target_timezone: str) -> datetime:
    """
    Convert datetime to target timezone.
    
    Args:
        dt: Source datetime
        target_timezone: Target timezone string (e.g., 'Europe/Paris')
    
    Returns:
        Converted datetime
    """
    if dt.tzinfo is None:
        dt = pytz.UTC.localize(dt)
    
    target_tz = pytz.timezone(target_timezone)
    return dt.astimezone(target_tz)

