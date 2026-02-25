import json
import os
from sqlmodel import SQLModel, Session, create_engine, select
from database import BusinessFeatures, UserFeatures

# 1. SETUP DATABASE CONNECTION
# We use an absolute path to be safe, or just local file
sqlite_file_name = "travel.db"
sqlite_url = f"sqlite:///{sqlite_file_name}"

engine = create_engine(sqlite_url, connect_args={"check_same_thread": False})

# 2. HELPER FUNCTIONS
def safe_float(val, default=0.0):
    try:
        return float(val) if val is not None else default
    except (ValueError, TypeError):
        return default

def safe_int(val, default=0):
    try:
        return int(val) if val is not None else default
    except (ValueError, TypeError):
        return default

def extract_business_features(line: str):
    """
    Extracts data from a single line of business.json
    """
    try:
        data = json.loads(line)
        b_id = data['business_id']
        b_name = data.get('name', "Unknown Restaurant")
        b_zip = data.get('postal_code', "")
        b_city = data.get('city', "")
        b_state = data.get('state', "")
        categories = data.get('categories') or ""

        # Determine if this business is a restaurant based on categories
        is_restaurant = False
        if categories:
            category_list = [c.strip().lower() for c in categories.split(",")]
            is_restaurant = any("restaurant" in c for c in category_list)

        lat = safe_float(data.get('latitude'), 0.0)
        long = safe_float(data.get('longitude'), 0.0)
        stars = safe_float(data.get('stars'), 3.0)
        review_count = safe_int(data.get('review_count'), 0)
        
        attrs = data.get('attributes')
        price = -1
        credit_card = -1
        reservations = -1
        wheelchair = -1
        
        if attrs:
            if isinstance(attrs, str):
                attrs = attrs.replace("'", '"').replace("False", "false").replace("True", "true")
                try: attrs = json.loads(attrs)
                except: attrs = {}
            
            if isinstance(attrs, dict):
                price = safe_int(attrs.get('RestaurantsPriceRange2'), -1)
                def get_bool(key):
                    val = str(attrs.get(key)).lower()
                    if val == 'true': return 1
                    elif val == 'false': return 0
                    return -1
                credit_card = get_bool('BusinessAcceptsCreditCards')
                reservations = get_bool('RestaurantsReservations')
                wheelchair = get_bool('WheelchairAccessible')
        
        return BusinessFeatures(
            business_id=b_id,
            name=b_name,
            postal_code=b_zip,
            city=b_city,
            state=b_state,
            categories=categories,
            is_restaurant=is_restaurant,
            stars=stars,
            review_count=review_count,
            lat=lat,
            long=long,
            price=price,
            credit_card=credit_card,
            reservations=reservations,
            wheelchair=wheelchair,
        )
    except Exception as e:
        # print(f"Skipping line: {e}") # Uncomment to debug
        return None

def extract_user_features(line: str):
    try:
        data = json.loads(line)
        u_id = data['user_id']
        review_count = safe_int(data.get('review_count'), 0)
        avg_stars = safe_float(data.get('average_stars'), 3.0)
        useful = safe_int(data.get('useful'), 0)
        fans = safe_int(data.get('fans'), 0)
        friends = data.get('friends', '')
        friends_count = 0 if (friends == 'None' or not friends) else len(friends.split(','))
        elite = data.get('elite', '')
        elite_count = 0 if (elite == 'None' or not elite) else len(elite.split(','))
        
        return UserFeatures(
            user_id=u_id, review_count=review_count, avg_stars=avg_stars,
            useful=useful, fans=fans, friends_count=friends_count, elite_count=elite_count
        )
    except Exception as e:
        return None

def _upsert_business_batch(session: Session, batch: list) -> None:
    """Insert or update businesses so re-running ETL does not hit UNIQUE errors."""
    if not batch:
        return
    ids = [b.business_id for b in batch]
    existing = {
        r.business_id: r
        for r in session.exec(
            select(BusinessFeatures).where(BusinessFeatures.business_id.in_(ids))
        ).all()
    }
    for obj in batch:
        if obj.business_id in existing:
            row = existing[obj.business_id]
            row.name = obj.name
            row.postal_code = obj.postal_code
            row.city = obj.city
            row.state = obj.state
            row.categories = obj.categories
            row.is_restaurant = obj.is_restaurant
            row.stars = obj.stars
            row.review_count = obj.review_count
            row.lat = obj.lat
            row.long = obj.long
            row.price = obj.price
            row.credit_card = obj.credit_card
            row.reservations = obj.reservations
            row.wheelchair = obj.wheelchair
            session.add(row)
        else:
            session.add(obj)
    session.commit()


def _upsert_user_batch(session: Session, batch: list) -> None:
    """Insert or update users so re-running ETL does not hit UNIQUE errors."""
    if not batch:
        return
    ids = [u.user_id for u in batch]
    existing = {
        r.user_id: r
        for r in session.exec(select(UserFeatures).where(UserFeatures.user_id.in_(ids))).all()
    }
    for obj in batch:
        if obj.user_id in existing:
            row = existing[obj.user_id]
            row.review_count = obj.review_count
            row.avg_stars = obj.avg_stars
            row.useful = obj.useful
            row.fans = obj.fans
            row.friends_count = obj.friends_count
            row.elite_count = obj.elite_count
            session.add(row)
        else:
            session.add(obj)
    session.commit()


# 3. MAIN EXECUTION LOOP
def process_data():
    print("--- Starting ETL Pipeline ---")
    
    # Create Tables
    SQLModel.metadata.create_all(engine)
    
    # Process Businesses (upsert: update existing, insert new)
    if os.path.exists("business.json"):
        print("Found business.json. Processing...")
        with Session(engine) as session:
            try:
                with open("business.json", "r", encoding='utf-8') as f:
                    batch = []
                    count = 0
                    for line in f:
                        obj = extract_business_features(line)
                        if obj:
                            batch.append(obj)
                        
                        if len(batch) >= 1000:
                            _upsert_business_batch(session, batch)
                            batch = []
                            count += 1000
                            print(f"Processed {count} businesses...")
                    
                    if batch:
                        _upsert_business_batch(session, batch)
                print("✅ Business processing complete.")
            except Exception as e:
                print(f"❌ Error processing business.json: {e}")
    else:
        print("⚠️ business.json NOT FOUND in current folder.")

    # Process Users (upsert: update existing, insert new)
    if os.path.exists("user.json"):
        print("Found user.json. Processing...")
        with Session(engine) as session:
            try:
                with open("user.json", "r", encoding='utf-8') as f:
                    batch = []
                    count = 0
                    for line in f:
                        obj = extract_user_features(line)
                        if obj:
                            batch.append(obj)
                        
                        if len(batch) >= 1000:
                            _upsert_user_batch(session, batch)
                            batch = []
                            count += 1000
                            print(f"Processed {count} users...")
                    
                    if batch:
                        _upsert_user_batch(session, batch)
                print("✅ User processing complete.")
            except Exception as e:
                print(f"❌ Error processing user.json: {e}")
    else:
        print("⚠️ user.json NOT FOUND in current folder.")

if __name__ == "__main__":
    process_data()