#!/usr/bin/env python3
"""
Script to complete Google Calendar OAuth authentication with authorization code
Usage: python3 complete_auth.py <authorization_code>
"""

import sys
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
TOKEN_PATH = Path(__file__).parent / 'token.json'
credentials_path = Path(__file__).parent / GOOGLE_CREDENTIALS_PATH

if len(sys.argv) < 2:
    print("Usage: python3 complete_auth.py <authorization_code>")
    print()
    print("Pour obtenir le code d'autorisation :")
    print("1. Exécutez d'abord : python3 get_auth_url.py")
    print("2. Ouvrez l'URL dans votre navigateur")
    print("3. Autorisez l'accès")
    print("4. Copiez le code qui apparaît dans l'URL après 'code='")
    exit(1)

auth_code = sys.argv[1]

if not credentials_path.exists():
    print(f"❌ Fichier credentials.json non trouvé: {credentials_path}")
    exit(1)

print("=" * 80)
print("🔐 Finalisation de l'authentification Google Calendar")
print("=" * 80)
print()

try:
    # Create OAuth flow
    flow = InstalledAppFlow.from_client_secrets_file(
        str(credentials_path), 
        SCOPES
    )
    
    # Complete the flow with the authorization code
    flow.redirect_uri = 'http://localhost:8080/'
    
    # Fetch token
    flow.fetch_token(code=auth_code)
    credentials = flow.credentials
    
    # Save token
    with open(TOKEN_PATH, 'w') as token:
        token.write(credentials.to_json())
    
    print("✅ Authentification réussie !")
    print(f"📄 Token sauvegardé dans: {TOKEN_PATH}")
    print()
    print("Vous pouvez maintenant utiliser le serveur MCP Google Calendar.")
    
except Exception as e:
    print(f"❌ Erreur lors de l'authentification: {e}")
    import traceback
    traceback.print_exc()

