# scrapers/eventbrite_playwright_scraper.py
import time
from playwright.sync_api import sync_playwright
from models.event_model import Event
from config import RATE_LIMIT_SECONDS, MAPBOX_TOKEN
from storage.storage import save_event
from utils.geocoding import parse_components, geocode_with_mapbox

BASE_URL = "https://www.eventbrite.es/d/spain--{city}/all-events/"

def scrape_eventbrite(city: str):
    events = []
    seen_urls = set()  # Track URLs to avoid duplicates
    page_number = 1
    print(f"Starting scraping for city: {city}")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        while True:
            page_url = f"{BASE_URL.format(city=city.lower())}?page={page_number}"
            print(f"\nLoading listing page {page_number}: {page_url}")
            page.goto(page_url)
            page.wait_for_timeout(2000)

            cards = page.query_selector_all("div.event-card")
            if not cards:
                print(f"No events found on page {page_number}, stopping pagination.")
                break

            print(f"Found {len(cards)} events on page {page_number}")

            # Step 1: collect URLs and basic info
            event_links = []
            for index, card in enumerate(cards, start=1):
                try:
                    link_tag = card.query_selector("a.event-card-link")
                    title_tag = card.query_selector("h3.event-card__clamp-line--two")
                    p_tags = card.query_selector_all("section.event-card-details p")
                    date_tag = p_tags[0] if len(p_tags) > 0 else None
                    venue_preview_tag = p_tags[1] if len(p_tags) > 1 else None

                    if not link_tag or not title_tag or not date_tag:
                        continue

                    title = title_tag.inner_text().strip()
                    date = date_tag.inner_text().strip()
                    preview_venue = venue_preview_tag.inner_text().strip() if venue_preview_tag else ""
                    url = link_tag.get_attribute("href")

                    # Skip if we've already seen this URL
                    if url in seen_urls:
                        print(f"\nCard {index} - SKIPPING DUPLICATE: {title}")
                        continue
                    
                    seen_urls.add(url)

                    print(f"\nCard {index} info:")
                    print(f"  Title: {title}")
                    print(f"  Date: {date}")
                    print(f"  Preview Venue: {preview_venue}")
                    print(f"  URL: {url}")

                    event_links.append({
                        "title": title,
                        "date": date,
                        "preview_venue": preview_venue,
                        "url": url
                    })
                except Exception as e:
                    print(f"Error reading card {index}: {e}")

            # Step 2: visit each event URL individually
            for idx, info in enumerate(event_links, start=1):
                print(f"\nVisiting event {idx}: {info['title']} -> {info['url']}")
                try:
                    page.goto(info["url"])
                    
                    # Wait for main content to load
                    try:
                        page.wait_for_selector('div[data-testid="mainInfo"], div.start-date-and-location', timeout=5000)
                    except:
                        pass
                    
                    # Additional wait for dynamic content
                    page.wait_for_timeout(3000)

                    # Extract event title from detail page (try both layouts)
                    detail_title = info["title"]  # fallback to card title
                    title_selector = page.query_selector('h1[data-testid="event-title"]')  # Layout 1 (newer)
                    if not title_selector:
                        title_selector = page.query_selector('h1.event-title')  # Layout 2 (older)
                    if not title_selector:
                        title_selector = page.query_selector('h1.EventTitle_wrapper__m_A6z')  # Alternative
                    if title_selector:
                        detail_title = title_selector.inner_text().strip()
                        print(f"  Detail Page Title: {detail_title}")

                    # Extract organizer (try both layouts)
                    organizer = ""
                    # Layout 1 (newer): data-testid based
                    organizer_selector = page.query_selector('a.OrganizerInfo_organizerName__KPdCf')
                    if not organizer_selector:
                        # Layout 2 (older): class based
                        organizer_selector = page.query_selector('strong.organizer-info__name-link')
                    if not organizer_selector:
                        # Fallbacks
                        organizer_selector = page.query_selector('div[data-testid="organizer-info"] a')
                    if not organizer_selector:
                        organizer_selector = page.query_selector('.organizer-info__name-link')
                    
                    if organizer_selector:
                        organizer = organizer_selector.inner_text().strip()
                        print(f"  Organizer: {organizer}")
                    else:
                        print(f"  Organizer: Not found")

                    # Extract detailed date/time (try both layouts)
                    detail_date = info["date"]  # fallback to card date
                    date_found = False
                    
                    # Layout 1 (newer): data-testid based
                    datetime_wrapper = page.query_selector('div[data-testid="event-datetime"]')
                    if datetime_wrapper:
                        date_span = datetime_wrapper.query_selector('span')
                        if date_span:
                            detail_date = date_span.inner_text().strip()
                            if detail_date:
                                date_found = True
                                print(f"  Date (Layout 1): {detail_date}")
                    
                    # Layout 2 (older): time tag based - try multiple methods
                    if not date_found:
                        # Wait for time tag to have content
                        try:
                            page.wait_for_function(
                                '() => { const time = document.querySelector("time.start-date-and-location__date"); return time && time.textContent.trim().length > 0; }',
                                timeout=5000
                            )
                        except:
                            pass
                        
                        time_tag = page.query_selector('time.start-date-and-location__date')
                        if time_tag:
                            # Method 1: Get datetime attribute
                            datetime_attr = time_tag.get_attribute('datetime')
                            
                            # Method 2: inner_text
                            detail_date = time_tag.inner_text().strip()
                            # Method 3: text_content
                            if not detail_date:
                                detail_date = time_tag.text_content().strip()
                            # Method 4: evaluate JavaScript
                            if not detail_date:
                                try:
                                    detail_date = page.evaluate('(element) => element.textContent', time_tag).strip()
                                except:
                                    pass
                            # Method 5: Use datetime attribute if text extraction failed
                            if not detail_date and datetime_attr:
                                detail_date = datetime_attr
                                print(f"  Date (datetime attr): {detail_date}")
                            
                            if detail_date:
                                date_found = True
                                print(f"  Date (Layout 2): {detail_date}")
                            else:
                                print(f"  Date: Time tag is empty after waiting")
                    
                    # Fallback: try to find ANY time element
                    if not date_found:
                        all_times = page.query_selector_all('time')
                        for time_elem in all_times:
                            try:
                                date_text = time_elem.text_content().strip()
                                if not date_text:
                                    date_text = page.evaluate('(element) => element.textContent', time_elem).strip()
                                if date_text and len(date_text) > 5 and 'from' in date_text.lower():
                                    detail_date = date_text
                                    date_found = True
                                    print(f"  Date (time scan): {detail_date}")
                                    break
                            except:
                                continue
                    
                    # Last resort: alternative selector
                    if not date_found:
                        date_div = page.query_selector('div.EventDetails_secondaryText__YIPTc')
                        if date_div:
                            date_text = date_div.inner_text().strip()
                            if date_text and not date_text.startswith("http"):
                                detail_date = date_text
                                date_found = True
                                print(f"  Date (Fallback): {detail_date}")
                    
                    if not date_found:
                        print(f"  Date: Using card date - {detail_date}")

                    # Extract venue
                    full_venue = info["preview_venue"]

                    address_tag = page.query_selector("address.Address_address__EUgPP")
                    loc_div_tag = page.query_selector("div.Location-module__addressWrapper___1mn7I")

                    if address_tag:
                        venue_name = address_tag.query_selector("h3").inner_text().strip() if address_tag.query_selector("h3") else ""
                        lines = [p.inner_text().strip() for p in address_tag.query_selector_all("p")]
                        full_venue = f"{venue_name}, " + ", ".join(lines) if venue_name else ", ".join(lines)
                        
                    elif loc_div_tag:
                         lines = [p.inner_text().strip() for p in loc_div_tag.query_selector_all("p")]
                         full_venue = ", ".join(lines)
                         
                    else:
                         print(f"  No detailed address found, using preview: {full_venue}")

                    # Parse components (now with preprocessing and fallback built-in)
                    parsed_components = parse_components(full_venue)
                    
                    # The parse_components function now has fallback logic built in
                    # It will only return empty dict if truly unparseable
                    if not parsed_components:
                         print(f"  ✗ Skipped: Unable to parse address - {full_venue}")
                         continue
                    
                    venue_name = parsed_components.get("venue") or ""
                    postal_code = parsed_components.get("postcode") or ""
                    city = parsed_components.get("city") or ""
                    street_address = ", ".join(
                        filter(None, [
                            parsed_components.get("road"),
                            parsed_components.get("house_number"),
                            parsed_components.get("unit"),
                            parsed_components.get("suburb")  # optional, for neighborhood
                        ])
                    )
                    
                    full_address = ", ".join(filter(None, [
                        street_address,
                        parsed_components.get("postcode"),
                        parsed_components.get("city")
                    ]))
                    
                    # Print final collected event details
                    print(f"  Final Event Data:")
                    print(f"    Title: {detail_title}")
                    print(f"    Organizer: {organizer}")
                    print(f"    Date: {detail_date}")
                    print(f"    Venue_full: {full_venue}")
                    print(f"    Venue_name: {venue_name}")
                    print(f"    Street_address: {street_address}")
                    print(f"    Postalcode: {postal_code}")
                    print(f"    City: {city}")
                    
                    # Geocode the venue address (with Valencia proximity bias)
                    lat, lng = geocode_with_mapbox(
                        full_address, 
                        MAPBOX_TOKEN,
                        proximity=(-0.3763, 39.4699) # Valencia city center coordinates
                    )
                    if lat and lng:
                        print(f"    Coordinates: {lat}, {lng}")
                    else:
                        print(f"    Coordinates: Not found")

                    event = Event(
                        title=detail_title,
                        organizer=organizer,
                        start_date=detail_date,
                        venue=venue_name,
                        street=street_address,
                        postcode=postal_code,
                        city=city,
                        latitude=lat,
                        longitude=lng,
                        source="eventbrite",
                        source_url=info["url"]
                    )
                    
                    events.append(event)
                    
                    # Save only selected fields to database
                    try:
                        event_data = {
                            "title": detail_title,
                            "organizer": organizer,
                            "start_date": detail_date,
                            "venue": venue_name,
                            "street": street_address,
                            "postcode": postal_code,
                            "city": city,
                            "latitude": lat,
                            "longitude": lng
                        }
                        city_aliases = {
                            "alacant": "alicante",
                            "elx": "elche",
                            "castelló de la plana": "castellon",
                            "castellón": "castellon",
                            "valència": "valencia",
                            "xavia": "javea",
                            "jàvea": "javea",
                            "alfaz del pi":"alfaz",
                            "l'alfas del pi":"alfaz",
                            "dénia":"denia"
                        }

                        normalized_city = city_aliases.get(city.lower(), city.lower())
                        is_new = save_event(normalized_city, event_data)
                        if is_new:
                            print(f"  ✓ Saved to database (new)")
                        else:
                            print(f"  ✓ Updated in database (duplicate)")
                    except Exception as save_error:
                        print(f"  ✗ Failed to save to database: {save_error}")

                except Exception as e:
                    print(f"Error processing event {idx}: {e}")

            print(f"Sleeping {RATE_LIMIT_SECONDS}s before next page...")
            time.sleep(RATE_LIMIT_SECONDS)
            page_number += 1

        browser.close()
    print(f"\nFinished scraping city: {city}, total events collected: {len(events)}")
    return events