#!/usr/bin/env python3
"""
Script to update calendar event time
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, timedelta
import base64

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from google_calendar_server import list_calendar_events, update_calendar_event


async def main():
    """Update event to 00:00 tonight"""
    
    print("=" * 80)
    print("🔄 Mise à jour de l'événement")
    print("=" * 80)
    print()
    
    # First, find the event
    print("🔍 Recherche de l'événement...")
    events_result = await list_calendar_events(
        calendar_id="primary",
        time_min=datetime.now().isoformat(),
        max_results=10
    )
    
    if not events_result.get("success"):
        print(f"❌ Erreur lors de la recherche: {events_result.get('error')}")
        return False
    
    events = events_result.get("events", [])
    
    # Find our event
    target_event = None
    for event in events:
        summary = event.get("summary", "")
        if "Rendez-vous avec Xavier et Jaswinder" in summary:
            target_event = event
            break
    
    if not target_event:
        print("❌ Événement non trouvé")
        return False
    
    event_id = target_event.get("id")
    print(f"✅ Événement trouvé: {event_id}")
    print(f"   Titre: {target_event.get('summary')}")
    print(f"   Actuel: {target_event.get('start', {}).get('dateTime', 'N/A')}")
    print()
    
    # Set new time to 00:00 tonight (29/11) in Europe/Paris timezone
    import pytz
    paris_tz = pytz.timezone("Europe/Paris")
    now = datetime.now(paris_tz)
    today = now.date()
    
    # Create datetime in Paris timezone
    event_start = paris_tz.localize(datetime.combine(today, datetime.min.time().replace(hour=0, minute=0)))
    event_end = event_start + timedelta(hours=1)  # 1 hour duration
    
    # Format for the API with timezone
    start_time_str = event_start.isoformat()
    end_time_str = event_end.isoformat()
    
    print(f"⏰ Nouvelle heure - Début: {event_start.strftime('%d/%m/%Y %H:%M')}")
    print(f"⏰ Nouvelle heure - Fin: {event_end.strftime('%d/%m/%Y %H:%M')}")
    print()
    print("Mise à jour en cours...")
    print()
    
    try:
        result = await update_calendar_event(
            event_id=event_id,
            start_time=start_time_str,
            end_time=end_time_str,
            calendar_id="primary"
        )
        
        print("=" * 80)
        if result.get("success"):
            print("✅ Événement mis à jour avec succès !")
            print("=" * 80)
            
            event = result.get("event", {})
            
            print(f"📅 Titre: {event.get('summary', 'N/A')}")
            
            start = event.get('start', {})
            if 'dateTime' in start:
                print(f"⏰ Nouveau début: {start['dateTime']}")
            else:
                print(f"⏰ Nouveau début: {start.get('date', 'N/A')}")
            
            end = event.get('end', {})
            if 'dateTime' in end:
                print(f"⏰ Nouvelle fin: {end['dateTime']}")
            else:
                print(f"⏰ Nouvelle fin: {end.get('date', 'N/A')}")
            
            if result.get('html_link'):
                print(f"🔗 Lien: {result['html_link']}")
                
        else:
            print("❌ Erreur lors de la mise à jour")
            print("=" * 80)
            print(f"Erreur: {result.get('error', 'Unknown error')}")
        
        print()
        print("=" * 80)
        
        return result.get("success", False)
        
    except Exception as e:
        print("=" * 80)
        print(f"❌ Exception lors de la mise à jour: {e}")
        print("=" * 80)
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)

