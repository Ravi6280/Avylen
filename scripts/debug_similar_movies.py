
import pickle
import numpy as np
from pathlib import Path
from movies.models import Title

MODEL_DIR = Path("ml_models")
TMDB_ID = 27205  # Inception

with open(MODEL_DIR / "content_similarity.pkl", "rb") as f:
    content = pickle.load(f)

indices = content["indices"]
cosine_sim = content["cosine_sim"]
metadata = content["metadata"]

print("\nCONTENT MODEL DIAGNOSTICS")
print("=" * 60)

print("Indices type:", type(indices))
print("Similarity shape:", cosine_sim.shape)

# Find Inception's position
idx = indices.get(TMDB_ID)

if idx is None:
    idx = indices.get(str(TMDB_ID))

if idx is None:
    raise ValueError("Inception TMDB ID not found in content indices")

print("Inception matrix index:", idx)

# Get similarity scores
scores = np.asarray(cosine_sim[idx]).ravel()
top_indices = np.argsort(scores)[::-1]

print("\nTOP 10 SIMILAR MOVIES")
print("-" * 60)

shown = 0

for position in top_indices:
    if position == idx:
        continue

    movie = metadata.iloc[position]

    print(
        movie["title"],
        "| TMDB:", movie["id"],
        "| Similarity:", round(float(scores[position]), 4)
    )

    shown += 1
    if shown == 10:
        break

print("\nAVYLEN CATALOGUE MATCHES")
print("-" * 60)

catalogue_ids = set(
    Title.objects.filter(
        content_type="movie",
        is_published=True,
        tmdb_id__isnull=False
    ).values_list("tmdb_id", flat=True)
)

print("Published mapped movie IDs:", sorted(catalogue_ids))

# Check which similar movies are already in AVYLEN
print("\nMATCHES WITH AVYLEN")
print("-" * 60)

for position in top_indices:
    if position == idx:
        continue

    movie = metadata.iloc[position]
    tmdb_id = int(movie["id"])

    if tmdb_id in catalogue_ids:
        print(
            movie["title"],
            "| TMDB:", tmdb_id,
            "| Similarity:", round(float(scores[position]), 4)
        )
