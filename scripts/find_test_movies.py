
import joblib
import pickle
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE_DIR / "ml_models"

collab = joblib.load(MODEL_DIR / "collaborative_model.joblib")

with open(MODEL_DIR / "content_similarity.pkl", "rb") as f:
    content = pickle.load(f)

metadata = content["metadata"]
collab_ids = set(map(int, collab["movie_ids"]))

candidates = [
    "Avatar",
    "Inception",
    "The Dark Knight",
    "Interstellar",
    "The Avengers",
    "Titanic",
    "Iron Man",
    "The Matrix",
    "Joker",
    "Toy Story",
    "The Lord of the Rings",
    "Harry Potter",
    "Gladiator",
    "The Shawshank Redemption",
    "Forrest Gump",
]

print("\nAVYLEN - VERIFIED TEST MOVIE CANDIDATES")
print("=" * 75)

for name in candidates:
    matches = metadata[
        metadata["title"].str.contains(name, case=False, na=False)
    ]

    if matches.empty:
        print(f"NOT FOUND: {name}")
        continue

    for _, movie in matches.iterrows():
        movie_id = int(movie["id"])
        compatible = movie_id in collab_ids

        print(
            f"{movie['title']:<45} "
            f"ID: {movie_id:<8} "
            f"Collaborative match: {compatible}"
        )

print("=" * 75)
