# storage/storage.py
from pymongo import MongoClient, ASCENDING
from pymongo.errors import DuplicateKeyError, ServerSelectionTimeoutError
from config import MONGO_URI, DB_NAME

try:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    # Test connection
    client.server_info()
    db = client[DB_NAME]
    print(f"✓ Connected to MongoDB: {DB_NAME}")
except ServerSelectionTimeoutError:
    print("✗ ERROR: Cannot connect to MongoDB. Is it running?")
    print(f"  Connection string: {MONGO_URI}")
    raise
except Exception as e:
    print(f"✗ ERROR: MongoDB connection failed: {e}")
    raise

def save_event(city: str, event_dict: dict):
    """
    Save event to MongoDB with duplicate prevention.
    Uses combination of title + venue + start_date as unique identifier.
    
    Args:
        city: City name (used as collection name)
        event_dict: Event data as dictionary (title, organizer, start_date, venue, city, latitude, longitude)
        
    Returns:
        bool: True if saved, False if duplicate
    """
    collection = db[city]
    
    # Drop old source_url index if it exists (one-time cleanup)
    try:
        collection.drop_index("source_url_1")
        print(f"    Dropped old source_url index")
    except:
        pass
    
    # Ensure unique compound index exists
    try:
        collection.create_index(
            [("title", ASCENDING), ("venue", ASCENDING), ("start_date", ASCENDING)], 
            unique=True,
            name="unique_event_idx"
        )
    except Exception as idx_error:
        # Index might already exist
        pass
    
    # Remove _id if it exists in the dictionary
    event_dict_clean = {k: v for k, v in event_dict.items() if k != '_id'}
    
    try:
        # Try to insert
        result = collection.insert_one(event_dict_clean)
        return True
    except DuplicateKeyError as e:
        # Event already exists (same title, venue, and date)
        print(f"    Duplicate detected (skipping)")
        return False
    except Exception as e:
        print(f"    Insert error: {e}")
        return False

def get_all_events(city: str):
    """Get all events for a city"""
    collection = db[city]
    return list(collection.find({}, {"_id": 0}))

def delete_all_events(city: str):
    """Delete all events for a city"""
    collection = db[city]
    result = collection.delete_many({})
    return result.deleted_count

def count_events(city: str):
    """Count events in a city collection"""
    collection = db[city]
    return collection.count_documents({})