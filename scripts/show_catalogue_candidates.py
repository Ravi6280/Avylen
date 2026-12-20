
import joblib
import pickle
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE_DIR / "ml_models"

# Load collaborative model
collab = joblib.load(MODEL_DIR / "collaborative_model.joblib")
movie_ids = collab["movie_ids"]

# Load content model
with open(MODEL_DIR / "content_similarity.pkl", "rb") as f:
    content = pickle.load(f)

metadata = content["metadata"]

print("\n========== COLLABORATIVE MODEL ==========")
print("Movie ID type:", type(movie_ids[0]))
print("First 10 collaborative movie IDs:")
print(movie_ids[:10])

print("\n========== CONTENT MODEL ==========")
print("Metadata ID type:", metadata["id"].dtype)
print("First 20 movies:")

print(
    metadata[["id", "title", "genres"]]
    .head(20)
    .to_string(index=False)
)

# Compare both model ID systems
collab_ids = set(map(str, movie_ids))
content_ids = set(metadata["id"].astype(str))

print("\n========== ID COMPATIBILITY ==========")
print("Collaborative movie count:", len(collab_ids))
print("Content movie count:", len(content_ids))
print("Matching IDs:", len(collab_ids & content_ids))
