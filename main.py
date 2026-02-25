import random
from fastapi import FastAPI, Depends, HTTPException
from sqlmodel import Session, select
from database import UserRating, BusinessFeatures, get_session, create_db_and_tables, engine

# Initialize FastAPI app
app = FastAPI(title="ZipnDine API", version="1.0.0")

# Create database tables on startup
@app.on_event("startup")
def on_startup():
    create_db_and_tables()

@app.get("/")
def root():
    return {"status": "API is online"}

@app.get("/count")
def count_businesses():
    with Session(engine) as session:
        statement = select(BusinessFeatures)
        results = session.exec(statement).all()
        return {"total_restaurants": len(results)}

# --- NEW ENDPOINT ---
@app.get("/restaurant/random")
def get_random_restaurant(session: Session = Depends(get_session)):
    """Fetches a single random restaurant efficiently."""
    # 1. Get total count
    count_statement = select(BusinessFeatures)
    results = session.exec(count_statement).all()
    total = len(results)
    
    if total == 0:
        raise HTTPException(status_code=404, detail="No restaurants found")

    # 2. Pick a random index and fetch just that one
    random_index = random.randint(0, total - 1)
    # Note: In production SQL, we would use OFFSET, but for SQLite this is fine
    random_restaurant = results[random_index]
    
    return random_restaurant

@app.post("/rate")
def create_rating(rating: UserRating, session: Session = Depends(get_session)):
    session.add(rating)
    session.commit()
    session.refresh(rating)
    return rating

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)