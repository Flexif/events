# utils/geocoding.py

import re
import requests
from postal.parser import parse_address

# -------------------------
# Constants
# -------------------------
PLACEHOLDER_ADDRESSES = [
    "location provided after booking",
    "valencia, valencia",
]

def preprocess_address_for_parser(address: str) -> str:
    address = re.sub(r'\bs/?n\b', '', address, flags=re.IGNORECASE)
    address = re.sub(r'\b(bajo|derecha|izquierda)\b', '', address, flags=re.IGNORECASE)

    address = re.sub(r'\s*,\s*,\s*', ', ', address)
    address = re.sub(r'\s+', ' ', address)
    address = address.strip().strip(',')

    parts = [p.strip() for p in address.split(',')]

    # ---- FIX: move standalone Roman numerals forward ----
    fixed_parts = []
    i = 0
    while i < len(parts):
        if (
            re.fullmatch(r'[ivxlcdm]+', parts[i], re.I)
            and i + 1 < len(parts)
            and re.search(r'[a-zA-Z]', parts[i + 1])
            and not re.search(r'\d', parts[i + 1])
        ):
            fixed_parts.append(f"{parts[i + 1]} {parts[i]}")
            i += 2
        else:
            fixed_parts.append(parts[i])
            i += 1

    parts = fixed_parts
    # ----------------------------------------------------
    processed_parts = []
    skip_next = False

    for i, part in enumerate(parts):
        if skip_next:
            skip_next = False
            continue

        if (
            i + 1 < len(parts)
            and re.fullmatch(r'[ivxlcdm]+', parts[i + 1], re.I)
            and re.search(r'[a-zA-Z]', part)
            and not re.search(r'\d', part)
            and not re.fullmatch(r'\d{4,5}', part)
        ):
            processed_parts.append(f"{part} {parts[i + 1]}")
            skip_next = True
        else:
            processed_parts.append(part)

    return ', '.join(processed_parts)


def extract_best_address(address: str) -> str:
    """Extract the best address part, attaching Roman numerals to street names."""
    print(f"\n[extract_best_address] Original address: {address}")
    parts = [p.strip() for p in address.split(",")]
    print(f"[extract_best_address] Split into parts: {parts}")

    street_start_idx = None
    
    for i, p in enumerate(parts):
        # Check if this is a Roman numeral
        is_roman = re.fullmatch(r"[ivxlcdm]+", p, re.I)
        
        # Check if this part starts with a 5-digit postal code
        is_postal_part = re.match(r"^\d{5}\b", p.strip())
        
        # Check if this has a street indicator (road, avenue, calle, etc.)
        has_street_indicator = re.search(
            r'\b(calle|carrer|avenida|avinguda|paseo|passeig|plaza|plaça|camino|camí|marina|real)\b',
            p, re.IGNORECASE
        )
        
        # If this is a street name (has street indicators or comes after Roman numeral)
        if has_street_indicator and not is_postal_part:
            # Check if previous part was a Roman numeral - if so, include it
            if i > 0 and re.fullmatch(r"[ivxlcdm]+", parts[i-1], re.I):
                street_start_idx = i - 1
                print(f"[extract_best_address] Found street with Roman numeral: '{parts[i-1]} {p}'")
            else:
                street_start_idx = i
                print(f"[extract_best_address] Found street: '{p}'")
            break
        
        # Skip Roman numerals by themselves (they might belong to the next street name)
        if is_roman:
            print(f"[extract_best_address] Found Roman numeral part: '{p}'")
            continue
        
        # Skip parts that start with postal codes
        if is_postal_part:
            print(f"[extract_best_address] Skipping postal code part: '{p}'")
            continue
        
        # Look for actual house numbers (1-4 digits, not postal codes)
        if re.search(r"\b\d{1,4}\b", p) and not is_postal_part:
            # Check if previous part was a Roman numeral - if so, include it
            if i > 0 and re.fullmatch(r"[ivxlcdm]+", parts[i-1], re.I):
                street_start_idx = i - 1
                print(f"[extract_best_address] Found house number with Roman numeral")
            else:
                street_start_idx = i
                print(f"[extract_best_address] Found house number: '{p}'")
            break
    
    # If we found a street, return from that point
    if street_start_idx is not None:
        result_parts = parts[street_start_idx:]
        result = ", ".join(result_parts)
        print(f"[extract_best_address] Returning from street: '{result}'")
        return result

    print(f"[extract_best_address] No street or house number found, returning original: '{address}'")
    return address

# -------------------------
# 1. Split venue from street
# -------------------------

def split_venue_from_address(address: str):
    """Split venue name from street address, handling Roman numerals."""
    print("Original address:", address)
    tokens = address.split(", ")
    venue_tokens = []
    street_tokens = []
    street_found = False
    roman_numeral_idx = None

    for i, token in enumerate(tokens):
        # Check if this part starts with a 5-digit postal code
        is_postal_part = re.match(r"^\d{5}\b", token.strip())
        
        # Check if this has a street indicator
        has_street_indicator = re.search(
            r'\b(calle|carrer|avenida|avinguda|paseo|passeig|plaza|plaça|camino|camí|marina|real)\b',
            token, re.IGNORECASE
        )
        
        # If the token is pure Roman numeral and no street found yet, mark it
        if re.fullmatch(r"[ivxlcdm]+", token, re.I) and not street_found:
            venue_tokens.append(token)
            roman_numeral_idx = i
            continue

        # If this token has a street indicator or house number (not postal code), it's street
        if (has_street_indicator or (re.search(r"\b\d{1,4}\b", token) and not is_postal_part)):
            street_found = True
            
            # If previous token was Roman numeral, attach it to this street part
            if roman_numeral_idx == i - 1:
                token = f"{token} {tokens[roman_numeral_idx]}"
                # Remove the Roman numeral from venue tokens
                venue_tokens.pop()
            
            street_tokens.append(token)
        else:
            if not street_found:
                venue_tokens.append(token)
            else:
                street_tokens.append(token)

    venue = ", ".join(venue_tokens).strip()
    street = ", ".join(street_tokens).strip()
    
    print(f"Split result - Venue: '{venue}' | Street: '{street}'")
    return venue, street

# -------------------------
# 2. Clean the street address
# -------------------------
def clean_address_for_parsing(address: str) -> str:
    """Clean and normalize the street address."""
    if not address:
        return ""

    # Remove parentheses
    address = re.sub(r"\([^)]*\)", "", address)

    # Remove special characters
    address = re.sub(r"[#*@%]", "", address)

    # Normalize commas and spaces
    address = re.sub(r"\s*,\s*", ", ", address)
    address = re.sub(r"\s+", " ", address).strip()

    # Deduplicate repeated numbers
    address = re.sub(r"\b(\d+)(?:,? \1)+\b", r"\1", address)

    # Deduplicate consecutive repeated road names
    parts = address.split(", ")
    cleaned_parts = []
    for p in parts:
        if not cleaned_parts or p.lower() != cleaned_parts[-1].lower():
            cleaned_parts.append(p)
    address = ", ".join(cleaned_parts)

    return address

# -------------------------
# 3. House number normalization
# -------------------------
def normalize_house_number(house_number: str) -> str:
    """Normalize house number format."""
    if not house_number:
        return ""
    hn = house_number.replace("nº", "").replace("Nº", "").strip()
    hn = re.sub(r"[^\w\s]", "", hn)
    parts = hn.split()
    digits_seen = set()
    cleaned_parts = []
    for part in parts:
        if part.isdigit():
            if part not in digits_seen:
                digits_seen.add(part)
                cleaned_parts.append(part)
        else:
            cleaned_parts.append(part)
    return " ".join(cleaned_parts).strip()

# -------------------------
# 4. Infer house number
# -------------------------
def infer_house_number(components: dict, street_address: str) -> str:
    """Infer house number from various address components."""
    # already normalized
    if "house_number" in components and components["house_number"]:
        return components["house_number"]

    # check 'house' or 'unit' for digits only
    for key in ["house", "unit"]:
        val = components.get(key, "")
        match = re.search(r"\d{1,4}", val)
        if match:
            return match.group(0)

    # check road tokens, ignore Roman numerals and postal codes
    road = components.get("road", "")
    for token in road.split():
        if re.fullmatch(r"[ivxlcdm]+", token, re.I):
            continue
        if re.fullmatch(r"\d{5}", token):  # Skip postal codes
            continue
        digits = re.findall(r"\d{1,4}", token)
        if digits:
            return digits[0]

    # last resort: full street address digits (but not postal codes)
    digits = re.findall(r"\b\d{1,4}\b", street_address)
    if digits:
        return digits[0]

    # no numeric house number found
    return ""

# -------------------------
# 5. Parse components (with fallback)
# -------------------------
def parse_components(address: str) -> dict:
    if not address or any(p in address.lower() for p in PLACEHOLDER_ADDRESSES):
        return {}

    # Preprocess the address first
    preprocessed = preprocess_address_for_parser(address)
    
    # Initialize these variables outside the if block
    venue = ""
    street = address  # Default to original address
    
    if preprocessed != address:
        # 1. Remove secondary POIs / garbage
        best_address = extract_best_address(preprocessed)

        # 2. Separate venue name from address
        venue, street = split_venue_from_address(best_address)

        # 3. If no street found, fallback to full address
        street = street or best_address

    # 4. Clean street for libpostal (always do this)
    street = clean_address_for_parsing(street)

    # Try parsing with libpostal
    try:
        parsed = parse_address(street)
        components = {k: v for v, k in parsed}
        print(f"[parse_components] Libpostal parsed: {components}")
    except Exception as e:
        print(f"[parse_components] Libpostal error: {e}")
        components = {}

    # FALLBACK: If parsing failed or road is incomplete, extract manually
    if not components or (not components.get("road") and not components.get("postcode")):
        print(f"[parse_components] Libpostal failed, using fallback extraction")
        
        # Extract postal code
        postal_match = re.search(r'\b\d{5}\b', street)
        postal_code = postal_match.group(0) if postal_match else ''
        
        # Extract city
        city_match = re.search(r'\b(valencia|valència)\b', street, re.IGNORECASE)
        city_extracted = city_match.group(0) if city_match else 'Valencia'
        
        # Extract road - everything before postal code or city
        if postal_code:
            road_part = street.split(postal_code)[0].strip().rstrip(',').strip()
        elif city_extracted and city_extracted.lower() in street.lower():
            road_part = street.lower().split(city_extracted.lower())[0].strip().rstrip(',').strip()
        else:
            # Just take first part before comma
            street_parts = street.split(',')
            road_part = street_parts[0].strip() if street_parts else ''
        
        # Try to extract house number from road part (1-4 digits only)
        house_num_match = re.search(r'\b(\d{1,4})\b', road_part)
        if house_num_match:
            house_num = house_num_match.group(1)
            # Remove house number from road
            road_part = re.sub(r'\b\d{1,4}\b', '', road_part).strip()
        else:
            house_num = ''
        
        components = {
            'venue': venue if venue else None,
            'road': road_part,
            'house_number': house_num,
            'postcode': postal_code,
            'city': city_extracted
        }
        
        print(f"[parse_components] Fallback components: {components}")
    else:
        # Libpostal succeeded but might have incomplete road name
        # If the road from libpostal is missing parts, reconstruct it
        libpostal_road = components.get("road", "")
        
        # Check if we need to reconstruct the full street name
        if libpostal_road and "marina" in street.lower() and "marina" not in libpostal_road.lower():
            # Extract the full street name before postal/city
            postal_match = re.search(r'\b\d{5}\b', street)
            if postal_match:
                full_road = street.split(postal_match.group(0))[0].strip().rstrip(',').strip()
            else:
                city_match = re.search(r'\b(valencia|valència)\b', street, re.IGNORECASE)
                if city_match:
                    full_road = street.split(city_match.group(0))[0].strip().rstrip(',').strip()
                else:
                    full_road = libpostal_road
            
            # Remove house number from full road if present
            house_num_match = re.search(r'\b(\d{1,4})\b', full_road)
            if house_num_match:
                components["house_number"] = house_num_match.group(1)
                full_road = re.sub(r'\b\d{1,4}\b', '', full_road).strip()
            
            components["road"] = full_road
            print(f"[parse_components] Reconstructed road: {full_road}")

    # 5. Normalize / infer house number
    if "house_number" in components:
        components["house_number"] = normalize_house_number(components["house_number"])

    hn = infer_house_number(components, street)
    if hn:
        components["house_number"] = hn

    # Accept split venue only if it looks like a venue
    if venue:
        if not re.search(r"\b(calle|avenida|paseo|plaza|muelle|camino|carrer|avinguda)\b", venue, re.I) \
           and not re.search(r"\b\d{5}\b", venue):
            components["venue"] = venue
        else:
            venue = ""   # ✅ invalidate bad split venue

    # Venue fallback from libpostal house (safe)
    if not venue and components.get("house"):
        house = components["house"].strip()

        if re.match(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", house):
            venue = re.sub(r"\b\d{1,4}\b", "", house).strip()
            components["venue"] = venue

    # 7. Validity check
    if not components.get("road") and not components.get("postcode") and not components.get("venue"):
        return {}

    return components


# -------------------------
# 6. Query builder (multi-pass)
# -------------------------
def build_queries(raw_address: str) -> list[str]:
    p = parse_components(raw_address)
    if not p:
        return []

    road = p.get("road")
    house_number = p.get("house_number")
    venue = p.get("venue")
    city = p.get("city")
    postcode = p.get("postcode")

    queries = []

    if road and house_number and city:
        queries.append(f"{road} {house_number}, {postcode or ''} {city}")

    if road and city:
        queries.append(f"{road}, {city}")

    if venue and city:
        queries.append(f"{venue}, {city}")

    if city:
        queries.append(city)

    return [q.strip() for q in queries if len(q.strip()) > 5]

# -------------------------
# 7. Confidence filter
# -------------------------
def is_valid(feature: dict, expected_city: str) -> bool:
    place = feature.get("place_name", "").lower()
    types = feature.get("place_type", [])

    if expected_city and expected_city.lower() not in place:
        return False

    return "address" in types or "poi" in types

# -------------------------
# 8. Mapbox geocoding
# -------------------------
def geocode_with_mapbox(address: str, mapbox_token: str, proximity=None):
    parsed = parse_components(address)
    if not parsed:
        return None, None

    expected_city = parsed.get("city", "")

    for query in build_queries(address):
        encoded = requests.utils.quote(query)
        url = f"https://api.mapbox.com/geocoding/v5/mapbox.places/{encoded}.json"

        params = {
            "access_token": mapbox_token,
            "limit": 3,
            "types": "address,poi",
            "country": "ES",
        }

        if proximity:
            params["proximity"] = f"{proximity[0]},{proximity[1]}"

        try:
            r = requests.get(url, params=params, timeout=5)
            if r.status_code != 200:
                continue

            for feature in r.json().get("features", []):
                if is_valid(feature, expected_city):
                    lng, lat = feature["geometry"]["coordinates"]
                    return lat, lng

        except requests.exceptions.RequestException:
            continue

    return None, None