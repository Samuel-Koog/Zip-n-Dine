import xgboost as xgb
import numpy as np
from typing import Dict, Any


class ModelInference:
    """XGBoost model inference class for rating prediction."""
    
    def __init__(self, model_path: str = 'model.json'):
        """
        Initialize the ModelInference class with a trained XGBoost model.
        
        Args:
            model_path (str): Path to the saved XGBoost model file
        """
        # Use Booster directly so we don't depend on scikit-learn.
        self.model = xgb.Booster()
        self.model.load_model(model_path)
    
    def predict(self, user_features: Dict[str, Any], business_features: Dict[str, Any]) -> float:
        """
        Predict rating based on user and business features.
        
        Args:
            user_features (dict): Dictionary containing user features
            business_features (dict): Dictionary containing business features
            
        Returns:
            float: Predicted rating score
        """
        # Extract business features (8 features)
        # Based on competition.py feature order: stars, review_count, lat, long, price, credit_card, reservations, wheelchair
        b_stars = float(business_features.get('stars', 3.0))
        b_review_count = int(business_features.get('review_count', 0))
        b_lat = float(business_features.get('lat', 0.0))
        b_long = float(business_features.get('long', 0.0))
        b_price = int(business_features.get('price', -1))
        b_credit_card = int(business_features.get('credit_card', -1))
        b_reservations = int(business_features.get('reservations', -1))
        b_wheelchair = int(business_features.get('wheelchair', -1))
        
        # Extract user features (6 features)  
        # Based on competition.py feature order: review_count, avg_stars, useful, fans, friends_count, elite_count
        u_review_count = int(user_features.get('review_count', 0))
        u_avg_stars = float(user_features.get('avg_stars', 3.0))
        u_useful = int(user_features.get('useful', 0))
        u_fans = int(user_features.get('fans', 0))
        u_friends_count = int(user_features.get('friends_count', 0))
        u_elite_count = int(user_features.get('elite_count', 0))
        
        # Compute rating deviation (user avg - business avg) as in competition.py
        rating_deviation = u_avg_stars - b_stars
        
        # Construct feature vector (15 features total)
        # Order matches competition.py: 8 business + 6 user + 1 derived
        features = np.array([
            b_stars, b_review_count, b_lat, b_long, b_price, b_credit_card, b_reservations, b_wheelchair,  # 8 business features
            u_review_count, u_avg_stars, u_useful, u_fans, u_friends_count, u_elite_count,  # 6 user features
            rating_deviation  # 1 derived feature
        ], dtype=np.float32).reshape(1, -1)
        
        # Generate prediction using Booster
        dmatrix = xgb.DMatrix(features)
        prediction = float(self.model.predict(dmatrix)[0])
        
        # Clamp prediction to valid rating range [1.0, 5.0] as in competition.py
        final_prediction = max(1.0, min(5.0, float(prediction)))
        
        return final_prediction
    
    def predict_batch(self, user_features_batch: list, business_features_batch: list) -> np.ndarray:
        """
        Predict ratings for a batch of user-business pairs.
        
        Args:
            user_features_batch (list): List of user feature dictionaries
            business_features_batch (list): List of business feature dictionaries
            
        Returns:
            np.ndarray: Array of predicted rating scores
        """
        if len(user_features_batch) != len(business_features_batch):
            raise ValueError("User and business feature batches must have the same length")
        
        batch_features = []
        for user_feat, business_feat in zip(user_features_batch, business_features_batch):
            # Extract features using the same logic as single prediction
            b_stars = float(business_feat.get('stars', 3.0))
            b_review_count = int(business_feat.get('review_count', 0))
            b_lat = float(business_feat.get('lat', 0.0))
            b_long = float(business_feat.get('long', 0.0))
            b_price = int(business_feat.get('price', -1))
            b_credit_card = int(business_feat.get('credit_card', -1))
            b_reservations = int(business_feat.get('reservations', -1))
            b_wheelchair = int(business_feat.get('wheelchair', -1))
            
            u_review_count = int(user_feat.get('review_count', 0))
            u_avg_stars = float(user_feat.get('avg_stars', 3.0))
            u_useful = int(user_feat.get('useful', 0))
            u_fans = int(user_feat.get('fans', 0))
            u_friends_count = int(user_feat.get('friends_count', 0))
            u_elite_count = int(user_feat.get('elite_count', 0))
            
            rating_deviation = u_avg_stars - b_stars
            
            features = [
                b_stars, b_review_count, b_lat, b_long, b_price, b_credit_card, b_reservations, b_wheelchair,
                u_review_count, u_avg_stars, u_useful, u_fans, u_friends_count, u_elite_count,
                rating_deviation
            ]
            batch_features.append(features)
        
        # Convert to numpy array and predict
        X_batch = np.array(batch_features, dtype=np.float32)
        dmatrix = xgb.DMatrix(X_batch)
        predictions = self.model.predict(dmatrix)
        
        # Clamp all predictions to valid range
        final_predictions = np.clip(predictions, 1.0, 5.0)
        
        return final_predictions
