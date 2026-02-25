import xgboost as xgb
import numpy as np
import json

# Dummy data just to create the model file structure 
# (In reality, you would load your real training data here)
# 15 features as defined in your project
X_train = np.random.rand(100, 15) 
y_train = np.random.rand(100)

print("Training model...")
model = xgb.XGBRegressor(
    n_estimators=10, # Kept small for speed
    max_depth=5,
    random_state=42
)
model.fit(X_train, y_train)

# SAVE THE MODEL
model.save_model("model.json")
print("Success! model.json has been saved.")