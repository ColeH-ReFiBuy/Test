import os
import sys
from datetime import datetime, timedelta
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
import urllib.request
import json

GOOGLE_CLIENT_ID = os.environ["GOOGLE_CLIENT_ID"]
GOOGLE_CLIENT_SECRET = os.environ["GOOGLE_CLIENT_SECRET"]
GOOGLE_REFRESH_TOKEN = os.environ["GOOGLE_REFRESH_TOKEN"]
SLACK_BOT_TOKEN = os.environ["SLACK_BOT_TOKEN"]
SLACK_USER_ID = os.environ["SLACK_USER_ID"]

def get_calendar_service():
    creds = Credentials(
        token=None,
        refresh_token=GOOGLE_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=GOOGLE_CLIENT_ID,
        client_secret=GOOGLE_CLIENT_SECRET,
    )
    return build("calendar", "v3", credentials=creds)

def get_upcoming_events(service, time_min, time_max):
    events_result = service.events().list(
        calendarId="primary",
        timeMin=time_min.isoformat() + "Z",
        timeMax=time_max.isoformat() + "Z",
        singleEvents=True,
        orderBy="startTime",
    ).execute()
    return events_result.get("items", [])

def send_slack_dm(message):
    # Open DM channel with user
    open_data = json.dumps({"users": SLACK_USER_ID}).encode()
    open_req = urllib.request.Request(
        "https://slack.com/api/conversations.open",
        data=open_data,
        headers={
            "Authorization": f"Bearer {SLACK_BOT_TOKEN}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(open_req) as resp:
        channel_id = json.loads(resp.read())["channel"]["id"]

    # Send message
    msg_data = json.dumps({"channel": channel_id, "text": message}).encode()
    msg_req = urllib.request.Request(
        "https://slack.com/api/chat.postMessage",
        data=msg_data,
        headers={
            "Authorization": f"Bearer {SLACK_BOT_TOKEN}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(msg_req) as resp:
        result = json.loads(resp.read())
        if not result.get("ok"):
            print(f"Slack error: {result}")

def format_event_time(event):
    start = event["start"].get("dateTime", event["start"].get("date"))
    if "T" in start:
        dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
        return dt.strftime("%I:%M %p")
    return "All day"

def check_upcoming_reminders():
    """Check for events starting in the next 10-20 minutes and send reminders."""
    service = get_calendar_service()
    now = datetime.utcnow()

    # Look for events starting in 10-20 minutes (gives ~15 min warning)
    window_start = now + timedelta(minutes=10)
    window_end = now + timedelta(minutes=20)

    events = get_upcoming_events(service, window_start, window_end)

    for event in events:
        summary = event.get("summary", "No title")
        time_str = format_event_time(event)
        location = event.get("location", "")

        msg = f":bell: *Reminder:* {summary} starts in ~15 minutes!"
        if location:
            msg += f"\n:round_pushpin: {location}"

        send_slack_dm(msg)
        print(f"Sent reminder for: {summary}")

def send_morning_summary():
    """Send a summary of today's events."""
    service = get_calendar_service()
    now = datetime.utcnow()

    # Get today's events (midnight to midnight UTC)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + timedelta(days=1)

    events = get_upcoming_events(service, today_start, today_end)

    if not events:
        send_slack_dm(":sunrise: *Good morning!* You have no events scheduled today.")
        print("Sent morning summary: no events")
        return

    msg = ":sunrise: *Good morning! Here's your schedule for today:*\n\n"
    for event in events:
        summary = event.get("summary", "No title")
        time_str = format_event_time(event)
        msg += f"• *{time_str}* - {summary}\n"

    msg += f"\n_You have {len(events)} event(s) today._"
    send_slack_dm(msg)
    print(f"Sent morning summary: {len(events)} events")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python calendar_notifier.py [reminder|morning]")
        sys.exit(1)

    mode = sys.argv[1]

    if mode == "reminder":
        check_upcoming_reminders()
    elif mode == "morning":
        send_morning_summary()
    else:
        print(f"Unknown mode: {mode}")
        sys.exit(1)
