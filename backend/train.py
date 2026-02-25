import xgboost as xgb
import numpy as np

# Dummy data just to create the model file structure
# (In reality, you would load your real training data here)
# 15 features as defined in your project
X_train = np.random.rand(100, 15)
y_train = np.random.rand(100)

print("Training model (Booster, no sklearn)...")

dtrain = xgb.DMatrix(X_train, label=y_train)

params = {
    "objective": "reg:squarederror",
    "eta": 0.1,
    "max_depth": 5,
    "subsample": 0.9,
    "colsample_bytree": 0.9,
    "seed": 42,
}

# Fewer rounds for speed; this is only a dummy model
num_boost_round = 50
booster = xgb.train(params, dtrain, num_boost_round=num_boost_round)

booster.save_model("model.json")
print("Success! model.json has been saved.")