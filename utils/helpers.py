# utils/helpers.py
from models.event_model import Event

def deduplicate_events(events):
    seen = set()
    unique_events = []

    for e in events:
        key = f"{e.title.strip().lower()}|{e.start_date}|{e.city.strip().lower()}"
        if key not in seen:
            seen.add(key)
            unique_events.append(e)
    return unique_events
