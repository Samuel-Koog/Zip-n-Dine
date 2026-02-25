import sys
import os
import time
import json
import numpy as np
from pyspark import SparkContext
from xgboost import XGBRegressor

# Roadmap:
# 1. Create spark context and load args, create evaluation function
# 2. Create helper functions for feature extraction (business and user)
# 3. Build feature vectors function (using feature data)
# 4. Load and preprocess feature data
# 5. Train XGBoost model (using train data)
# 6. Generate predictions (using test data)
# 7. Write results to output file and compute description stats

"""
Method Description:

For this competition, I implemented a model-based recommendation system using XGBoost,
building off my task2_2 in Assignment 3. After initializing Spark context, my workflow
involves defining functions for business.json/user.json feature extraction and creating 
feature vectors before preprocessing data to train the XGBRegressor model that generates 
final predictions.

Overall, my approach was similar to my previous submission; however, I made some key changes to improve 
my RMSE. First, I expanded to 15 features: adding 5 more content-based features from business.json 
(Latitude/Longitude, CreditCardAcceptance, RestaurantReservations, and WheelchairAccessible), 2 more from 
user.json (friends and elite years), and 1 derived from calculation (rating deviation between user rating 
and business stars). This hybrid feature approach improved my RMSE as including inherent business metadata 
features helped better handle cold starts (unrated businesses) and additional user social engagement features 
improved evaluation of user credibility. However, my most impactful change was calculating the deviation 
between user rating and business stars as this enabled the model to estimate user-specific relationships 
with businesses using residuals. Furthermore, to optimize the code, I used Spark .mapPartitions to parallel 
process feature vectors and broadcast to reduce overhead for business/user features. I also converted 
preprocessed data to NumPy arrays in order to increase training efficiency and improved handling missing 
values by setting defaults to -1 rather than 0, allowing the model to recognize categorical missing values.

My developments to hybrid feature engineering, distributed processing, and handling missing values 
proved effective as they decreased my RMSE from an initial .9833 to .9790 with a runtime hovering 
around 150-200s, satisfying the assignment baseline of RMSE <.9800 and runtime <25min.

Error Distribution:
>=0 and <1: 102260
>=1 and <2: 32793
>=2 and <3: 6178
>=3 and <4: 813
>=4: 0

RMSE:
0.9790023019025508

Execution Time (Best):
153.88863062858582s
"""


# CREATE SPARK CONTEXT, LOAD ARGS, EVALUATION FUNCTION

start_time = time.time()
sc = SparkContext('local[*]', 'competition_hybrid')
sc.setLogLevel('ERROR')
folder_path = sys.argv[1]
test_file_name = sys.argv[2]
output_file_name = sys.argv[3]
train_path = os.path.join(folder_path, "yelp_train.csv")
user_path = os.path.join(folder_path, "user.json")
business_path = os.path.join(folder_path, "business.json")
test_path = test_file_name if os.path.isabs(test_file_name) else os.path.join(folder_path, test_file_name)
# evaluation function for RMSE and error buckets
def evaluate_predictions(y_true, y_pred):
    # absolute diff between predictions and validation
    diffs = np.abs(np.array(y_true) - np.array(y_pred))
    # predictions in error buckets
    error_buckets = [
        int(np.sum(diffs < 1)),
        int(np.sum((diffs >= 1) & (diffs < 2))),
        int(np.sum((diffs >= 2) & (diffs < 3))),
        int(np.sum((diffs >= 3) & (diffs < 4))),
        int(np.sum(diffs >= 4))
    ]
    rmse = float(np.sqrt(np.mean((np.array(y_true) - np.array(y_pred)) ** 2)))
    return error_buckets, rmse


# HELPER FUNCTIONS FOR FEATURE EXTRACTION (BUSINESS/USER)

# handle missing values/errors
def safe_float(val, default=0.0):
    try: return float(val) if val is not None else default # float or default (missing)
    except (ValueError, TypeError): return default
def safe_int(val, default=0):
    try: return int(val) if val is not None else default # int or default (missing)
    except (ValueError, TypeError): return default
# business features
def extract_business_features(line):
    # add latitude, longitude, creditcard, reservation, wheelchair
    try:
        data = json.loads(line)
        b_id = data['business_id']
        # location content (lat/long)
        lat = safe_float(data.get('latitude'), 0.0)
        long = safe_float(data.get('longitude'), 0.0)
        # stars, review
        stars = safe_float(data.get('stars'), 3.0)
        review_count = safe_int(data.get('review_count'), 0)
        attrs = data.get('attributes')
        # default -1 for missing
        price = -1
        credit_card = -1
        reservations = -1
        wheelchair = -1
        if attrs:
            # handle str/dict
            if isinstance(attrs, str):
                attrs = attrs.replace("'", '"').replace("False", "false").replace("True", "true")
                try: attrs = json.loads(attrs)
                except: attrs = {}
            if isinstance(attrs, dict):
                price = safe_int(attrs.get('RestaurantsPriceRange2'), -1) # check price range
                # convert bool to int
                def get_bool(key):
                    val = str(attrs.get(key)).lower()
                    if val == 'true': return 1
                    elif val == 'false': return 0
                    return -1 # missing
                credit_card = get_bool('BusinessAcceptsCreditCards')
                reservations = get_bool('RestaurantsReservations')
                wheelchair = get_bool('WheelchairAccessible')
        # (business_id, feature_vec)
        return (b_id, (stars, review_count, lat, long, price, credit_card, reservations, wheelchair))
    except:
        return None
# user features
def extract_user_features(line):
    # add friends, elite
    try:
        data = json.loads(line)
        u_id = data['user_id']
        # review, avg stars, useful, fans
        review_count = safe_int(data.get('review_count'), 0)
        avg_stars = safe_float(data.get('average_stars'), 3.0)
        useful = safe_int(data.get('useful'), 0)
        fans = safe_int(data.get('fans'), 0)
        # engagement features
        friends = data.get('friends', '')
        friends_count = 0 if (friends == 'None' or not friends) else len(friends.split(','))
        elite = data.get('elite', '')
        elite_count = 0 if (elite == 'None' or not elite) else len(elite.split(',')) # elite years
        # (user_id, feature_vec)
        return (u_id, (review_count, avg_stars, useful, fans, friends_count, elite_count))
    except:
        return None


# BUILD FEATURE VECTORS FUNCTION

def create_feature_vector(partition, b_feat_dict, u_feat_dict):
    # default vectors for cold start (-1 for missing)
    def_b = (3.0, 0, 0.0, 0.0, -1, -1, -1, -1)
    def_u = (0, 3.0, 0, 0, 0, 0)
    # initialize batches
    batch_features = []
    batch_targets = []
    batch_ids = []
    for row in partition:
        user_id = row[0]
        business_id = row[1]
        b_vec = b_feat_dict.value.get(business_id, def_b)
        u_vec = u_feat_dict.value.get(user_id, def_u)
        # compute user avg - business avg for residuals
        rating_deviation = u_vec[1] - b_vec[0]
        # construct final vector (15 features)
        features = [
            b_vec[0], b_vec[1], b_vec[2], b_vec[3], b_vec[4], b_vec[5], b_vec[6], b_vec[7],  # 8 business features
            u_vec[0], u_vec[1], u_vec[2], u_vec[3], u_vec[4], u_vec[5],  # 6 user features
            rating_deviation
        ]
        batch_features.append(features)
        batch_ids.append((user_id, business_id))
        # extract rating if present
        if len(row) > 2:
            batch_targets.append(float(row[2]))
    return batch_features, batch_targets, batch_ids


# LOAD AND PREPROCESS FEATURE DATA

# load feature data, broadcast
b_rdd = sc.textFile(business_path).map(extract_business_features).filter(lambda x: x is not None)
b_map = b_rdd.collectAsMap()
b_broadcast = sc.broadcast(b_map)
u_rdd = sc.textFile(user_path).map(extract_user_features).filter(lambda x: x is not None)
u_map = u_rdd.collectAsMap()
u_broadcast = sc.broadcast(u_map)
# load and preprocess train data
raw_train = sc.textFile(train_path)
header_train = raw_train.first()
train_rdd = raw_train.filter(lambda x: x != header_train).map(lambda x: x.split(','))
# map train data to feature vecs in partitions
def train_mapper(partition):
    feats, targets, _ = create_feature_vector(partition, b_broadcast, u_broadcast)
    return zip(feats, targets)
processed_train = train_rdd.mapPartitions(train_mapper).collect() # mapPartitions for efficiency
# convert to numpy for efficiency xgboost
X_train_full = np.array([x[0] for x in processed_train], dtype='float32')
y_train_full = np.array([x[1] for x in processed_train], dtype='float32')


# TRAIN XGBOOST MODEL (using train data)

model = XGBRegressor(
    n_estimators=900,
    max_depth=5,
    learning_rate=0.06,
    subsample=0.9,
    colsample_bytree=0.9,
    random_state=42,
    n_jobs=-1
)
model.fit(X_train_full, y_train_full)


# GENERATE PREDICTIONS (using test data)

# load and preprocess test data
raw_test = sc.textFile(test_path)
header_test = raw_test.first()
test_rdd = raw_test.filter(lambda x: x != header_test).map(lambda x: x.split(','))
# map test data to feature vecs in partitions
def test_mapper(partition):
    feats, targets, ids = create_feature_vector(partition, b_broadcast, u_broadcast)
    # handle test data missing labels
    if len(targets) != len(ids):
        targets = [None] * len(ids)
    return zip(ids, feats, targets)
test_data = test_rdd.mapPartitions(test_mapper).collect()
# convert to numpy and generate pred
X_test = np.array([x[1] for x in test_data], dtype='float32')
test_ids = [x[0] for x in test_data]
y_test_val = [x[2] for x in test_data]
predictions = model.predict(X_test)


# WRITE RESULTS TO OUTPUT FILE AND COMPUTE DESCRIPTION STATS

with open(output_file_name, 'w') as f:
    f.write("user_id, business_id, prediction\n")
    for (uid, bid), pred in zip(test_ids, predictions):
        final_pred = max(1.0, min(5.0, pred))  # set pred range
        f.write(f"{uid},{bid},{final_pred}\n")
# print description (error distribution, RMSE, total execution time) on validation
valid_rate = [y for y in y_test_val if y is not None]
if len(valid_rate) > 0:
    valid_indices = [i for i, y in enumerate(y_test_val) if y is not None]
    y_true_valid = np.array([y_test_val[i] for i in valid_indices])
    y_pred_valid = np.array([max(1.0, min(5.0, x)) for x in predictions[valid_indices]]) # set pred range
    buckets, val_rmse = evaluate_predictions(y_true_valid, y_pred_valid)
    print("Error Distribution:")
    print(f">=0 and <1: {buckets[0]}")
    print(f">=1 and <2: {buckets[1]}")
    print(f">=2 and <3: {buckets[2]}")
    print(f">=3 and <4: {buckets[3]}")
    print(f">=4: {buckets[4]}\n")
    print(f"RMSE: {val_rmse}\n")
duration = time.time() - start_time
print(f"Execution Time: {duration}s")


