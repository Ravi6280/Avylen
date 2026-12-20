
import os
import sys
import joblib
import pickle
import sklearn
import numpy as np
from pathlib import Path
from scipy.sparse import load_npz

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE_DIR / "ml_models"

print("=" * 60)
print("AVYLEN - ML MODEL LOADING TEST")
print("=" * 60)

print(f"\nPython version: {sys.version.split()[0]}")
print(f"Scikit-learn version: {sklearn.__version__}")

# 1. Collaborative filtering model
print("\n[1/3] Loading collaborative model...")

model_path = MODEL_DIR / "collaborative_model.joblib"
collaborative_model = joblib.load(model_path)

print("Loaded successfully!")
print("Object type:", type(collaborative_model))

if isinstance(collaborative_model, dict):
    print("Dictionary keys:", list(collaborative_model.keys()))

    svd = collaborative_model["svd"]
    movie_ids = collaborative_model["movie_ids"]
    user_ids = collaborative_model["user_ids"]

    print("SVD components:", svd.components_.shape)
    print("Movie IDs:", len(movie_ids))
    print("User IDs:", len(user_ids))
else:
    raise TypeError("Unexpected collaborative model format")

# 2. Collaborative ratings matrix
print("\n[2/3] Loading collaborative matrix...")

matrix_path = MODEL_DIR / "collaborative_matrix.npz"
ratings_matrix = load_npz(matrix_path)

print("Loaded successfully!")
print("Matrix shape:", ratings_matrix.shape)
print("Non-zero ratings:", ratings_matrix.nnz)

# 3. Content similarity model
print("\n[3/3] Loading content similarity model...")

content_path = MODEL_DIR / "content_similarity.pkl"

with open(content_path, "rb") as file:
    content_model = pickle.load(file)

print("Loaded successfully!")
print("Dictionary keys:", list(content_model.keys()))

indices = content_model["indices"]
cosine_sim = content_model["cosine_sim"]
metadata = content_model["metadata"]

print("Similarity matrix shape:", cosine_sim.shape)
print("Movie metadata shape:", metadata.shape)
print("Metadata columns:", list(metadata.columns))

# 4. Compatibility checks
print("\n[4/4] Checking model compatibility...")

assert ratings_matrix.shape[0] == len(user_ids), \
    "User count does not match ratings matrix"

assert ratings_matrix.shape[1] == len(movie_ids), \
    "Movie count does not match ratings matrix"

assert cosine_sim.shape[0] == cosine_sim.shape[1], \
    "Content similarity matrix is not square"

assert cosine_sim.shape[0] == len(metadata), \
    "Content metadata count does not match similarity matrix"

print("All compatibility checks passed!")

print("\n" + "=" * 60)
print("AVYLEN ML MODELS LOADED SUCCESSFULLY")
print("=" * 60)
