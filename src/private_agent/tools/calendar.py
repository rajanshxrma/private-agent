"""Calendar tool via AppleScript (Calendar.app) -- no extra dependencies needed."""

import subprocess

from private_agent.tools._applescript import escape
from private_agent.tools._dates import normalize_date


def create_calendar_event(title: str, start_date: str, start_time: str = "09:00") -> str:
    """Create a new event on the user's default Calendar.

    Args:
        title: The event title.
        start_date: Date in MM/DD/YYYY format, e.g. "07/10/2026".
        start_time: Time in 24-hour HH:MM format, e.g. "14:30". Defaults to 09:00.
    """
    # An eval run found the model frequently computes its own start_date
    # in a format that can't be trusted (see _dates.py) -- unlike a
    # reminder's optional due_date, an event can't just skip having a date, so an untrustworthy value is a
    # clear failure asking for a real date rather than a silent guess.
    normalized = normalize_date(start_date)
    if normalized is None:
        return (
            f"Could not create the event: '{start_date}' isn't a date I can trust "
            "(expected MM/DD/YYYY). Please give an exact date."
        )
    start_date = normalized
    title_e = escape(title)
    script = f'''
    set theDate to date "{start_date} {start_time}"
    tell application "Calendar"
        -- On macOS 27, targeting Calendar while it isn't running errors
        -- with -600 ("Application isn't running") instead of auto-launching
        -- it the way AppleScript historically did. launch is idempotent and
        -- doesn't bring the app forward, so it's safe to do every call.
        launch
        tell calendar 1
            make new event with properties {{summary:"{title_e}", start date:theDate, end date:(theDate + 1 * hours)}}
        end tell
    end tell
    '''
    result = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if result.returncode != 0:
        return f"Failed to create event: {result.stderr.strip()}"
    return f"Created event '{title}' on {start_date} at {start_time}."
