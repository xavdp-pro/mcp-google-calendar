#!/usr/bin/env python3
"""
Script to delete calendar event
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from google_calendar_server import list_calendar_events, delete_calendar_event


async def main():
    """Delete the test event"""
    
    print("=" * 80)
    print("🗑️  Suppression de l'événement")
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
        if "Rendez-vous avec Xavier et Jaswinder" in summary or "Rendez-vous de test" in summary:
            target_event = event
            break
    
    if not target_event:
        print("❌ Événement non trouvé")
        return False
    
    event_id = target_event.get("id")
    print(f"✅ Événement trouvé: {event_id}")
    print(f"   Titre: {target_event.get('summary')}")
    print(f"   Date: {target_event.get('start', {}).get('dateTime', 'N/A')}")
    print()
    print("Suppression en cours...")
    print()
    
    try:
        result = await delete_calendar_event(
            event_id=event_id,
            calendar_id="primary"
        )
        
        print("=" * 80)
        if result.get("success"):
            print("✅ Événement supprimé avec succès !")
        else:
            print("❌ Erreur lors de la suppression")
            print(f"Erreur: {result.get('error', 'Unknown error')}")
        
        print("=" * 80)
        
        return result.get("success", False)
        
    except Exception as e:
        print("=" * 80)
        print(f"❌ Exception lors de la suppression: {e}")
        print("=" * 80)
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)

