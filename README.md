# Google Calendar MCP Server

MCP Server for Google Calendar with MariaDB persistence and Qdrant RAG indexing.

## Features

- **Full Calendar Operations**: List, create, update, and delete calendar events
- **Natural Language Date Parsing**: Supports dates like "tomorrow at 14h", "next Monday", "in 2 weeks"
- **Conflict Detection**: Automatically detects scheduling conflicts
- **MariaDB Persistence**: All events and actions are stored in the database
- **Qdrant RAG Indexing**: Events are indexed for semantic search and memory
- **Multi-calendar Support**: Work with multiple calendars
- **Timezone Handling**: Automatic timezone conversion

## Setup

### 1. Install Dependencies

```bash
pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client
pip install python-dateutil pytz
pip install mcp
```

### 2. Google Calendar API Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select existing one
3. Enable Google Calendar API
4. Create OAuth 2.0 Client ID credentials
5. Download credentials as JSON
6. Save as `credentials.json` in this directory

### 3. Environment Configuration

Create a `.env` file in this directory:

```env
# Google Calendar API Configuration
GOOGLE_APPLICATION_CREDENTIALS=credentials.json
CALENDAR_ID=primary

# Virtual environment path (shared venv)
VENV_PATH=/apps/aj7/venv
```

### 4. Database Migration

Run the migration to create the `calendar_events` table:

```bash
cd /apps/aj7/app/backend
python migrations/add_calendar_events_table.py
```

### 5. First Run

On first run, the server will open a browser for OAuth authentication. After authentication, a `token.json` file will be created automatically.

## Usage

### As MCP Server

The server can be used with any MCP-compatible client:

```bash
python google_calendar_server.py
```

### Available Tools

- `list_calendar_events`: List events with natural language date support
- `create_calendar_event`: Create events with conflict detection
- `update_calendar_event`: Update existing events
- `delete_calendar_event`: Delete events
- `get_calendar_info`: Get calendar information

### Example Natural Language Dates

- "tomorrow at 14h"
- "next Monday"
- "in 2 weeks"
- "2024-12-25 10:00"
- "lundi prochain à 15h30"

## Database Schema

Events are stored in the `calendar_events` table with:
- Google event ID
- Summary, description, location
- Start/end times
- Attendees (JSON)
- Action type (created, updated, deleted, listed)
- Metadata (full Google API response)

## RAG Integration

All events are automatically indexed in Qdrant for semantic search. This allows agents to:
- Search for events by description
- Find similar events
- Remember past calendar actions
- Provide context-aware responses

## Notes

- Code and comments are in English
- Communication with users is in French
- No database transactions or integrity constraints (as per project rules)
- Database user: aj7, database name: aj7
- Password stored in `/apps/aj7/etc/mysql/localhost/passwd`

---

## Support

If you find this project useful and would like to support its development, you can buy me a coffee:

[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-support-FFDD00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black)](https://buymeacoffee.com/xavdp)
