# models/event_model.py
from pydantic import BaseModel
from typing import Optional

class Event(BaseModel):
    title: str = ""
    organizer: str = ""
    start_date: str  # ISO8601
    venue: str = ""
    street: str = ""
    postcode: str = ""
    city: str = ""
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    source: str = ""  # Used during scraping only
    source_url: str = ""  # Used during scraping only