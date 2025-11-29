#!/usr/bin/env python3
"""
Test script to create a calendar event via MCP Google Calendar server
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, timedelta

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

# Import the create_calendar_event function from server
from google_calendar_server import create_calendar_event


async def main():
    """Test creating calendar event"""
    
    print("=" * 80)
    print("🧪 Test de création d'événement Google Calendar")
    print("=" * 80)
    print()
    
    # Get current date
    now = datetime.now()
    
    # Set event to 00:00 tonight (today at 00:00 = minuit ce soir)
    import pytz
    paris_tz = pytz.timezone("Europe/Paris")
    now_paris = datetime.now(paris_tz)
    today = now_paris.date()
    
    # Create datetime in Paris timezone
    event_start = paris_tz.localize(datetime.combine(today, datetime.min.time().replace(hour=0, minute=0)))
    event_end = event_start + timedelta(hours=1)  # 1 hour duration
    
    # Format for the API with timezone
    start_time_str = event_start.isoformat()
    end_time_str = event_end.isoformat()
    
    # Event details
    summary = "Rendez-vous avec Xavier et Jaswinder"
    description = "Rendez-vous de test créé via le serveur MCP Google Calendar AJ8 - Test à 00:00"
    location = None
    attendees = ["xavdp@pm.me", "jaswinder.bs@gmail.com"]
    
    print(f"📅 Résumé: {summary}")
    print(f"⏰ Début: {event_start.strftime('%d/%m/%Y %H:%M')} (Europe/Paris)")
    print(f"⏰ Fin: {event_end.strftime('%d/%m/%Y %H:%M')} (Europe/Paris)")
    print(f"👥 Participants: {', '.join(attendees)}")
    print(f"📝 Description: {description}")
    print(f"📅 Format ISO - Début: {start_time_str}")
    print(f"📅 Format ISO - Fin: {end_time_str}")
    print()
    print("Création de l'événement en cours...")
    print()
    
    try:
        result = await create_calendar_event(
            summary=summary,
            start_time=start_time_str,
            end_time=end_time_str,
            description=description,
            location=location,
            attendees=attendees,
            calendar_id="primary",
            timezone="Europe/Paris"
        )
        
        print("=" * 80)
        if result.get("success"):
            print("✅ Événement créé avec succès !")
            print("=" * 80)
            
            event = result.get("event", {})
            
            print(f"📅 Titre: {event.get('summary', 'N/A')}")
            
            start = event.get('start', {})
            if 'dateTime' in start:
                print(f"⏰ Début: {start['dateTime']}")
            else:
                print(f"⏰ Début: {start.get('date', 'N/A')}")
            
            end = event.get('end', {})
            if 'dateTime' in end:
                print(f"⏰ Fin: {end['dateTime']}")
            else:
                print(f"⏰ Fin: {end.get('date', 'N/A')}")
            
            if event.get('location'):
                print(f"📍 Lieu: {event['location']}")
            
            if event.get('attendees'):
                print(f"👥 Participants:")
                for attendee in event['attendees']:
                    status = attendee.get('responseStatus', 'needsAction')
                    email = attendee.get('email', 'N/A')
                    print(f"   - {email} ({status})")
            
            if result.get('html_link'):
                print(f"🔗 Lien: {result['html_link']}")
            
            if result.get('conflicts'):
                print()
                print(f"⚠️  {len(result['conflicts'])} conflit(s) détecté(s)")
                for conflict in result['conflicts']:
                    print(f"   - {conflict.get('summary', 'N/A')} à {conflict.get('start', {}).get('dateTime', 'N/A')}")
            else:
                print()
                print("✅ Aucun conflit détecté")
                
        else:
            print("❌ Erreur lors de la création de l'événement")
            print("=" * 80)
            print(f"Erreur: {result.get('error', 'Unknown error')}")
        
        print()
        print("=" * 80)
        
        return result.get("success", False)
        
    except Exception as e:
        print("=" * 80)
        print(f"❌ Exception lors de la création: {e}")
        print("=" * 80)
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)

