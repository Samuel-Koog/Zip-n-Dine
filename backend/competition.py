import sys
import time
from typing import Dict, Tuple, List

import numpy as np
import xgboost as xgb
from sqlmodel import Session, select

from database import engine, UserRating, UserFeatures, BusinessFeatures

# Optional: use Spark for feature building when Java is available
try:
    from pyspark import SparkContext
    _SPARK_AVAILABLE = True
except Exception:
    SparkContext = None  # type: ignore
    _SPARK_AVAILABLE = False


"""
Refactored competition script for Zip-n-Dine.

Goals:
- Keep the original Spark + XGBoost hybrid feature engineering and model
  configuration as intact as possible.
- Use live app data: UserRating, UserFeatures, BusinessFeatures from travel.db.
- Train an XGBoost model that is compatible with backend.inference.ModelInference
  (same 15-feature vector: 8 business, 6 user, 1 rating deviation).
- Save the trained model to model.json so the FastAPI app can serve
  on-demand recommendations via /recommendations using ModelInference.

This script is meant to be run offline (batch training). Online,
recommendations are served through backend/main.py using the saved model.
"""


def evaluate_predictions(y_true: np.ndarray, y_pred: np.ndarray) -> Tuple[List[int], float]:
    """Compute error buckets and RMSE, matching the original competition logic."""
    diffs = np.abs(y_true - y_pred)
    error_buckets = [
        int(np.sum(diffs < 1)),
        int(np.sum((diffs >= 1) & (diffs < 2))),
        int(np.sum((diffs >= 2) & (diffs < 3))),
        int(np.sum((diffs >= 3) & (diffs < 4))),
        int(np.sum(diffs >= 4)),
    ]
    rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
    return error_buckets, rmse


def safe_float(val, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (ValueError, TypeError):
        return default


def safe_int(val, default: int = 0) -> int:
    try:
        return int(val) if val is not None else default
    except (ValueError, TypeError):
        return default


def build_business_feature_map(session: Session) -> Dict[str, Tuple[float, int, float, float, int, int, int, int]]:
    """
    Build the business feature dictionary equivalent to the original
    extract_business_features output, but from BusinessFeatures DB rows.
    """
    stmt = select(BusinessFeatures)
    rows = session.exec(stmt).all()

    feature_map: Dict[str, Tuple[float, int, float, float, int, int, int, int]] = {}
    for b in rows:
        if not b.business_id:
            continue
        stars = safe_float(b.stars, 3.0)
        review_count = safe_int(b.review_count, 0)
        lat = safe_float(b.lat, 0.0)
        long = safe_float(b.long, 0.0)
        price = safe_int(b.price, -1)
        credit_card = safe_int(b.credit_card, -1)
        reservations = safe_int(b.reservations, -1)
        wheelchair = safe_int(b.wheelchair, -1)

        feature_map[b.business_id] = (
            stars,
            review_count,
            lat,
            long,
            price,
            credit_card,
            reservations,
            wheelchair,
        )
    return feature_map


def build_user_feature_map(session: Session) -> Dict[str, Tuple[int, float, int, int, int, int]]:
    """
    Build the user feature dictionary equivalent to the original
    extract_user_features output, but from UserFeatures DB rows.
    """
    stmt = select(UserFeatures)
    rows = session.exec(stmt).all()

    feature_map: Dict[str, Tuple[int, float, int, int, int, int]] = {}
    for u in rows:
        if not u.user_id:
            continue
        review_count = safe_int(u.review_count, 0)
        avg_stars = safe_float(u.avg_stars, 3.0)
        useful = safe_int(u.useful, 0)
        fans = safe_int(u.fans, 0)
        friends_count = safe_int(u.friends_count, 0)
        elite_count = safe_int(u.elite_count, 0)

        feature_map[u.user_id] = (
            review_count,
            avg_stars,
            useful,
            fans,
            friends_count,
            elite_count,
        )
    return feature_map


def create_feature_vector(partition, b_feat_dict, u_feat_dict):
    """
    Original create_feature_vector logic, unchanged in structure:
    builds 15-feature vectors using business and user feature maps.
    """
    def_b = (3.0, 0, 0.0, 0.0, -1, -1, -1, -1)
    def_u = (0, 3.0, 0, 0, 0, 0)

    batch_features = []
    batch_targets = []
    batch_ids = []

    for row in partition:
        user_id = row[0]
        business_id = row[1]
        rating = float(row[2]) if len(row) > 2 else None

        b_vec = b_feat_dict.value.get(business_id, def_b)
        u_vec = u_feat_dict.value.get(user_id, def_u)

        rating_deviation = u_vec[1] - b_vec[0]

        features = [
            b_vec[0],
            b_vec[1],
            b_vec[2],
            b_vec[3],
            b_vec[4],
            b_vec[5],
            b_vec[6],
            b_vec[7],
            u_vec[0],
            u_vec[1],
            u_vec[2],
            u_vec[3],
            u_vec[4],
            u_vec[5],
            rating_deviation,
        ]
        batch_features.append(features)
        batch_ids.append((user_id, business_id))
        if rating is not None:
            batch_targets.append(rating)

    return batch_features, batch_targets, batch_ids


# Default feature vectors for cold start (same as create_feature_vector)
_DEF_B = (3.0, 0, 0.0, 0.0, -1, -1, -1, -1)
_DEF_U = (0, 3.0, 0, 0, 0, 0)


def _build_feature_vectors_python(
    rating_rows: List[Tuple[str, str, float]],
    b_map: Dict[str, Tuple[float, int, float, float, int, int, int, int]],
    u_map: Dict[str, Tuple[int, float, int, int, int, int]],
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Build 15-dim feature vectors and targets in plain Python (no Spark).
    Same logic as create_feature_vector; used when Java/PySpark is not available.
    """
    batch_features: List[List[float]] = []
    batch_targets: List[float] = []
    for user_id, business_id, rating in rating_rows:
        b_vec = b_map.get(business_id, _DEF_B)
        u_vec = u_map.get(user_id, _DEF_U)
        rating_deviation = u_vec[1] - b_vec[0]
        features = [
            b_vec[0], b_vec[1], b_vec[2], b_vec[3], b_vec[4], b_vec[5], b_vec[6], b_vec[7],
            u_vec[0], u_vec[1], u_vec[2], u_vec[3], u_vec[4], u_vec[5],
            rating_deviation,
        ]
        batch_features.append(features)
        batch_targets.append(rating)
    X = np.array(batch_features, dtype="float32")
    y = np.array(batch_targets, dtype="float32")
    return X, y


def _train_model_from_db_no_spark(model_output_path: str, user_id: str | None = None) -> None:
    """Train XGBoost Booster from DB using plain Python (no Java/Spark required)."""
    start_time = time.time()
    with Session(engine) as session:
        stmt = select(UserRating)
        if user_id:
            stmt = stmt.where(UserRating.user_id == user_id)
        ratings = list(session.exec(stmt))
        if not ratings:
            print("No user ratings found in the database. Nothing to train on.")
            return
        suffix = f" for user_id={user_id}." if user_id else "."
        print(f"Loaded {len(ratings)} ratings from UserRating (no-Spark path){suffix}")
        b_map = build_business_feature_map(session)
        u_map = build_user_feature_map(session)

    rating_rows = [
        (r.user_id, r.business_id, r.rating) for r in ratings if r.user_id and r.business_id
    ]
    X_train_full, y_train_full = _build_feature_vectors_python(rating_rows, b_map, u_map)
    if X_train_full.shape[0] == 0:
        print("No training examples after feature construction.")
        return

    print(f"Training on {X_train_full.shape[0]} examples with {X_train_full.shape[1]} features.")
    dtrain = xgb.DMatrix(X_train_full, label=y_train_full)
    params = {
        "objective": "reg:squarederror",
        "eta": 0.06,
        "max_depth": 5,
        "subsample": 0.9,
        "colsample_bytree": 0.9,
        "seed": 42,
    }
    num_boost_round = 900
    booster = xgb.train(params, dtrain, num_boost_round=num_boost_round)
    booster.save_model(model_output_path)
    print(f"Saved trained model to {model_output_path}")
    duration = time.time() - start_time
    print(f"Training Execution Time: {duration}s")


def train_model_from_db(model_output_path: str = "model.json", user_id: str | None = None) -> None:
    """
    Train an XGBoost model using ratings and features stored in travel.db.

    - Reads UserRating as labels.
    - Reads BusinessFeatures and UserFeatures as feature sources.
    - Uses Spark to build feature vectors when Java is available; otherwise uses plain Python.
    - Trains XGBRegressor and saves it to model_output_path.
    """
    start_time = time.time()

    if _SPARK_AVAILABLE:
        try:
            sc = SparkContext("local[*]", "zipndine_recommender")
            sc.setLogLevel("ERROR")
        except Exception as e:
            print(f"Spark/Java unavailable ({e}). Using plain Python for training.")
            _train_model_from_db_no_spark(model_output_path, user_id=user_id)
            return
    else:
        print("PySpark not installed. Using plain Python for training.")
        _train_model_from_db_no_spark(model_output_path, user_id=user_id)
        return

    try:
        with Session(engine) as session:
            stmt = select(UserRating)
            if user_id:
                stmt = stmt.where(UserRating.user_id == user_id)
            ratings = list(session.exec(stmt))

            if not ratings:
                print("No user ratings found in the database. Nothing to train on.")
                sc.stop()
                return

            suffix = f" for user_id={user_id}." if user_id else "."
            print(f"Loaded {len(ratings)} ratings from UserRating{suffix}")

            b_map = build_business_feature_map(session)
            u_map = build_user_feature_map(session)

        b_broadcast = sc.broadcast(b_map)
        u_broadcast = sc.broadcast(u_map)

        rating_rows = [
            (r.user_id, r.business_id, r.rating) for r in ratings if r.user_id and r.business_id
        ]
        ratings_rdd = sc.parallelize(rating_rows)

        def train_mapper(partition):
            feats, targets, _ = create_feature_vector(partition, b_broadcast, u_broadcast)
            return list(zip(feats, targets))

        processed_train = ratings_rdd.mapPartitions(train_mapper).collect()

        if not processed_train:
            print("No training examples after feature construction.")
            sc.stop()
            return

        X_train_full = np.array([x[0] for x in processed_train], dtype="float32")
        y_train_full = np.array([x[1] for x in processed_train], dtype="float32")

        print(f"Training on {X_train_full.shape[0]} examples with {X_train_full.shape[1]} features.")

        dtrain = xgb.DMatrix(X_train_full, label=y_train_full)
        params = {
            "objective": "reg:squarederror",
            "eta": 0.06,
            "max_depth": 5,
            "subsample": 0.9,
            "colsample_bytree": 0.9,
            "seed": 42,
        }
        num_boost_round = 900
        booster = xgb.train(params, dtrain, num_boost_round=num_boost_round)

        booster.save_model(model_output_path)
        print(f"Saved trained model to {model_output_path}")
    finally:
        sc.stop()

    duration = time.time() - start_time
    print(f"Training Execution Time: {duration}s")


def main():
    """
    CLI entrypoint.

    Usage:
        python backend/competition.py [model_output_path]

    Default model_output_path is "model.json".
    """
    if len(sys.argv) > 1:
        model_out = sys.argv[1]
    else:
        model_out = "model.json"

    train_model_from_db(model_out)


if __name__ == "__main__":
    main()