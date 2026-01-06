from scrapers import eventbrite_playwright_scraper
from config import Cities

def main():
    for city in Cities:
        print(f"Scraping Eventbrite for {city}...")
        # Events are now saved immediately during scraping
        city_events = eventbrite_playwright_scraper.scrape_eventbrite(city)
        
        print(f"Completed scraping {len(city_events)} events for {city}")

    print("All events scraped and saved successfully.")

if __name__ == "__main__":
    main()