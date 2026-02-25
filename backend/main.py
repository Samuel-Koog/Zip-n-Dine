import os
import random
from typing import List

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, select

from database import (
    UserRating,
    BusinessFeatures,
    UserFeatures,
    get_session,
    create_db_and_tables,
    engine,
)
from inference import ModelInference
from competition import train_model_from_db


app = FastAPI(title="ZipnDine API", version="1.0.0")

# Allow app (Expo, simulator, device) to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_model_cache: dict[str, ModelInference] = {}


def _user_model_path(user_id: str) -> str:
    os.makedirs("models", exist_ok=True)
    safe = "".join(ch for ch in user_id if ch.isalnum() or ch in ("-", "_"))
    return os.path.join("models", f"{safe}.json")


def get_model_for_user(user_id: str) -> tuple[ModelInference, bool]:
    """
    Return (model, trained_flag) for this user_id.
    If the user has a trained model artifact, load it; otherwise fall back to base model.json.
    """
    model_path = _user_model_path(user_id)
    trained = os.path.exists(model_path)
    chosen_path = model_path if trained else "model.json"
    cache_key = f"{user_id}:{chosen_path}"
    if cache_key not in _model_cache:
        _model_cache[cache_key] = ModelInference(chosen_path)
    return _model_cache[cache_key], trained


@app.on_event("startup")
def on_startup() -> None:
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


@app.get("/restaurants/search")
def search_restaurants(
    zip_code: str,
    query: str | None = None,
    limit: int = 20,
    session: Session = Depends(get_session),
):
    """
    Search for restaurants in a given ZIP code, optionally filtered by name.
    Always restricted to businesses marked as restaurants.
    """

    statement = select(BusinessFeatures).where(
        BusinessFeatures.is_restaurant == True
    ).where(BusinessFeatures.postal_code == zip_code)

    if query:
        statement = statement.where(BusinessFeatures.name.contains(query))

    results = session.exec(statement).all()

    if not results:
        raise HTTPException(status_code=404, detail="No restaurants found")

    return results[:limit]


@app.get("/restaurant/random")
def get_random_restaurant(
    zip_code: str | None = None, session: Session = Depends(get_session)
):
    """Fetch a random restaurant, optionally filtered by zip code."""

    statement = select(BusinessFeatures).where(
        BusinessFeatures.is_restaurant == True  # only actual restaurants
    )

    if zip_code:
        statement = statement.where(BusinessFeatures.postal_code == zip_code)

    results = session.exec(statement).all()

    if not results:
        raise HTTPException(status_code=404, detail="No restaurants found")

    random_restaurant = random.choice(results)
    return random_restaurant


@app.post("/rate")
def create_rating(rating: UserRating, session: Session = Depends(get_session)):
    # Upsert: allow users to change ratings for the same business
    stmt = select(UserRating).where(
        (UserRating.user_id == rating.user_id) & (UserRating.business_id == rating.business_id)
    )
    existing = session.exec(stmt).first()
    if existing:
        existing.rating = rating.rating
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return existing
    session.add(rating)
    session.commit()
    session.refresh(rating)
    return rating


@app.get("/ratings")
def get_user_ratings(user_id: str, session: Session = Depends(get_session)):
    rows: List[UserRating] = list(session.exec(select(UserRating).where(UserRating.user_id == user_id)))
    return [{"business_id": r.business_id, "rating": r.rating} for r in rows]


@app.get("/users/suggest")
def suggest_user_ids(prefix: str = "", limit: int = 8, session: Session = Depends(get_session)):
    # Suggest from existing user profiles only (created via /users/create)
    ids = {
        u
        for u in session.exec(select(UserFeatures.user_id)).all()
        if u and u != "demo-user"
    }
    prefix_l = (prefix or "").lower()
    matches = [i for i in ids if i.lower().startswith(prefix_l)]
    matches.sort()
    return matches[:limit]


@app.post("/users/create")
def create_user(user_id: str, session: Session = Depends(get_session)):
    if not user_id:
        raise HTTPException(status_code=400, detail="Missing user_id")
    existing = session.exec(select(UserFeatures).where(UserFeatures.user_id == user_id)).first()
    if existing:
        return {"status": "exists", "user_id": user_id}
    profile = UserFeatures(user_id=user_id)
    session.add(profile)
    session.commit()
    return {"status": "created", "user_id": user_id}


@app.get("/recommendations")
def get_recommendations(
    user_id: str,
    zip_code: str,
    limit: int = 10,
    cuisine: str | None = None,
    session: Session = Depends(get_session),
):
    """
    Recommend restaurants for a user in a given ZIP code using the XGBoost model.
    Only returns businesses marked as restaurants and not already rated by the user.
    """

    model, trained = get_model_for_user(user_id)

    # Fetch user features or fall back to defaults
    user_stmt = select(UserFeatures).where(UserFeatures.user_id == user_id)
    user_row = session.exec(user_stmt).first()

    if user_row is None:
        user_features = {
            "review_count": 0,
            "avg_stars": 3.0,
            "useful": 0,
            "fans": 0,
            "friends_count": 0,
            "elite_count": 0,
        }
    else:
        user_features = {
            "review_count": user_row.review_count or 0,
            "avg_stars": user_row.avg_stars or 3.0,
            "useful": user_row.useful or 0,
            "fans": user_row.fans or 0,
            "friends_count": user_row.friends_count or 0,
            "elite_count": user_row.elite_count or 0,
        }

    # Exclude businesses the user has already rated
    rated_stmt = select(UserRating).where(UserRating.user_id == user_id)
    rated_rows: List[UserRating] = list(session.exec(rated_stmt))
    rated_business_ids = {row.business_id for row in rated_rows}

    # Candidate restaurants in this ZIP code (optionally filtered by cuisine)
    candidates_stmt = (
        select(BusinessFeatures)
        .where(BusinessFeatures.is_restaurant == True)
        .where(BusinessFeatures.postal_code == zip_code)
    )
    if cuisine:
        candidates_stmt = candidates_stmt.where(
            BusinessFeatures.categories.contains(cuisine)
        )
    all_candidates: List[BusinessFeatures] = list(session.exec(candidates_stmt))

    candidate_businesses = [
        b for b in all_candidates if b.business_id not in rated_business_ids
    ]

    if not candidate_businesses:
        raise HTTPException(
            status_code=404,
            detail="No unrated restaurants found for this user in the given ZIP code",
        )

    # Build feature batches
    business_features_batch = []
    user_features_batch = []

    for b in candidate_businesses:
        business_feat = {
            "stars": b.stars if b.stars is not None else 3.0,
            "review_count": b.review_count or 0,
            "lat": b.lat or 0.0,
            "long": b.long or 0.0,
            "price": b.price if b.price is not None else -1,
            "credit_card": b.credit_card if b.credit_card is not None else -1,
            "reservations": b.reservations if b.reservations is not None else -1,
            "wheelchair": b.wheelchair if b.wheelchair is not None else -1,
        }
        business_features_batch.append(business_feat)
        user_features_batch.append(user_features)

    predictions = model.predict_batch(user_features_batch, business_features_batch)

    # Attach scores and sort
    scored = []
    for b, score in zip(candidate_businesses, predictions):
        scored.append(
            {
                "business_id": b.business_id,
                "name": b.name,
                "postal_code": b.postal_code,
                "categories": b.categories,
                "stars": b.stars,
                "review_count": b.review_count,
                "price": b.price,
                "predicted_rating": float(score),
            }
        )

    scored.sort(key=lambda x: x["predicted_rating"], reverse=True)

    return {"trained": trained, "results": scored[:limit]}


@app.post("/retrain")
def retrain_model(user_id: str):
    """
    Retrain the XGBoost model from all stored ratings and overwrite model.json.
    This is called from the mobile app after the user finishes rating.
    """
    try:
        model_path = _user_model_path(user_id)
        train_model_from_db(model_path, user_id=user_id)
        # Clear cached models for this user so new Booster is used on next request
        for k in list(_model_cache.keys()):
            if k.startswith(f"{user_id}:"):
                _model_cache.pop(k, None)
        return {"status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Retraining failed: {e}")


@app.get("/zip_suggestions")
def zip_suggestions(
    prefix: str,
    limit: int = 8,
    session: Session = Depends(get_session),
):
    """
    Suggest ZIP codes and cities matching the numeric prefix the user is typing.
    Returns distinct (postal_code, city, state) combinations.
    """
    if not prefix:
        raise HTTPException(status_code=400, detail="Missing prefix")

    stmt = (
        select(BusinessFeatures)
        .where(BusinessFeatures.is_restaurant == True)
        .where(
            BusinessFeatures.postal_code.like(f"{prefix}%")
            | (BusinessFeatures.city.is_not(None))
            & (BusinessFeatures.city.ilike(f"{prefix}%"))
        )
        .where(BusinessFeatures.postal_code.is_not(None))
    )
    rows: List[BusinessFeatures] = list(session.exec(stmt))

    seen: dict[str, dict] = {}
    for b in rows:
        if not b.postal_code:
            continue
        if b.postal_code not in seen:
            seen[b.postal_code] = {
                "postal_code": b.postal_code,
                "city": b.city,
                "state": b.state,
            }
            if len(seen) >= limit:
                break

    if not seen:
        raise HTTPException(status_code=404, detail="No ZIP suggestions found")

    return list(seen.values())


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)