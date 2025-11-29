#!/usr/bin/env python3
"""
Script to get Google Calendar OAuth authorization URL
"""

import os
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow
from dotenv import load_dotenv

# Load environment
env_path = Path(__file__).parent / ".env"
if env_path.exists():
    load_dotenv(env_path)

SCOPES = ['https://www.googleapis.com/auth/calendar']
GOOGLE_CREDENTIALS_PATH = os.getenv('GOOGLE_APPLICATION_CREDENTIALS', 'credentials.json')
credentials_path = Path(__file__).parent / GOOGLE_CREDENTIALS_PATH

if not credentials_path.exists():
    print(f"❌ Fichier credentials.json non trouvé: {credentials_path}")
    exit(1)

print("=" * 80)
print("🔐 Google Calendar OAuth Authentication")
print("=" * 80)
print()
print(f"📄 Credentials file: {credentials_path}")
print()

try:
    # Create OAuth flow
    flow = InstalledAppFlow.from_client_secrets_file(
        str(credentials_path), 
        SCOPES
    )
    
    # Get authorization URL
    flow.redirect_uri = 'http://localhost:8080/'  # Default for installed apps
    auth_url, _ = flow.authorization_url(prompt='consent')
    
    print("✅ URL d'authentification générée !")
    print()
    print("=" * 80)
    print("🔗 COPIEZ CE LIEN ET OUVREZ-LE DANS VOTRE NAVIGATEUR :")
    print("=" * 80)
    print()
    print(auth_url)
    print()
    print("=" * 80)
    print()
    print("📋 Instructions :")
    print("1. Ouvrez le lien ci-dessus dans votre navigateur")
    print("2. Connectez-vous avec votre compte Google")
    print("3. Autorisez l'accès au calendrier")
    print("4. Copiez le code d'autorisation qui apparaîtra")
    print("5. Ensuite, exécutez : python3 complete_auth.py <code>")
    print()
    
except Exception as e:
    print(f"❌ Erreur lors de la génération de l'URL: {e}")
    import traceback
    traceback.print_exc()

