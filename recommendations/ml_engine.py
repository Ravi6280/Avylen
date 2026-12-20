"""
AVYLEN recommendation adapter.

Loads the existing MovieLens SVD and content-similarity artifacts once, then
builds a temporary user vector from ratings submitted inside AVYLEN.
All catalogue matching is done with verified TMDB movie IDs, never Django PKs.
"""
from functools import lru_cache
from pathlib import Path
import pickle
import os


from django.conf import settings

from movies.models import Title, UserRating

def _ml_artifacts_available():
    if os.getenv("DISABLE_ML_RECOMMENDATIONS", "False").lower() == "true":
        return False
    model_dir = Path(settings.BASE_DIR) / "ml_models"
    return all(
        (model_dir / name).exists()
        for name in (
            "collaborative_model.joblib",
            "collaborative_matrix.npz",
            "content_similarity.pkl",
        )
    )

@lru_cache(maxsize=1)
def load_recommendation_artifacts():
    model_dir = Path(settings.BASE_DIR) / "ml_models"
    required = [
        model_dir / "collaborative_model.joblib",
        model_dir / "collaborative_matrix.npz",
        model_dir / "content_similarity.pkl",
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError(
            "Missing AVYLEN ML artifacts: " + ", ".join(missing)
        )

    import joblib
    import numpy as np

    collaborative = joblib.load(required[0])
    ratings_matrix = __import__("scipy.sparse", fromlist=["load_npz"]).load_npz(required[1])

    with required[2].open("rb") as file:
        content = pickle.load(file)

    svd = collaborative["svd"]
    movie_ids = np.asarray(collaborative["movie_ids"], dtype=np.int64)
    metadata = content["metadata"].reset_index(drop=True)
    cosine_sim = np.asarray(content["cosine_sim"])
    indices = content["indices"]

    if ratings_matrix.shape != (len(collaborative["user_ids"]), len(movie_ids)):
        raise ValueError("Collaborative model and ratings matrix dimensions do not match.")
    if svd.components_.shape[1] != len(movie_ids):
        raise ValueError("SVD component dimensions do not match the movie ID list.")
    if cosine_sim.shape != (len(metadata), len(metadata)):
        raise ValueError("Content similarity matrix and metadata dimensions do not match.")
    if "id" not in metadata.columns or "title" not in metadata.columns:
        raise ValueError("Content metadata must contain 'id' and 'title' columns.")

    collab_positions = {int(movie_id): index for index, movie_id in enumerate(movie_ids)}
    content_positions = {
        int(movie_id): index for index, movie_id in enumerate(metadata["id"])
    }
    common_ids = np.asarray(
        sorted(set(collab_positions).intersection(content_positions)),
        dtype=np.int64,
    )
    if len(common_ids) == 0:
        raise ValueError("The collaborative and content models have no common movie IDs.")

    collab_common_positions = np.asarray(
        [collab_positions[int(movie_id)] for movie_id in common_ids],
        dtype=np.int64,
    )
    content_common_positions = np.asarray(
        [content_positions[int(movie_id)] for movie_id in common_ids],
        dtype=np.int64,
    )

    return {
        "svd": svd,
        "movie_ids": movie_ids,
        "ratings_matrix": ratings_matrix,
        "metadata": metadata,
        "cosine_sim": cosine_sim,
        "indices": indices,
        "collab_positions": collab_positions,
        "content_positions": content_positions,
        "common_ids": common_ids,
        "collab_common_positions": collab_common_positions,
        "content_common_positions": content_common_positions,
    }


def _percentile_scores(values):
    import numpy as np
    import pandas as pd
    values = np.asarray(values, dtype=float)
    if len(values) == 0:
        return values
    return pd.Series(values).rank(method="average", pct=True).to_numpy()


def _ordered_published_titles(tmdb_ids, limit, exclude_title_id=None):
    ids = [int(value) for value in tmdb_ids]
    if not ids:
        return []

    query = Title.objects.filter(
        is_published=True,
        content_type=Title.ContentType.MOVIE,
        tmdb_id__in=ids,
    )
    if exclude_title_id is not None:
        query = query.exclude(pk=exclude_title_id)

    by_tmdb_id = {title.tmdb_id: title for title in query}
    return [by_tmdb_id[value] for value in ids if value in by_tmdb_id][:limit]


def get_personalized_recommendations(user, limit=12):
    if not _ml_artifacts_available():
        return []
    """
    Generate recommendations for a real AVYLEN account from that account's
    own movie ratings. A rating is usable only when its Title has a TMDB ID
    present in the trained MovieLens model.
    """
    if not user or not user.is_authenticated:
        return []

    ratings = list(
        UserRating.objects.filter(
            user=user,
            title__content_type=Title.ContentType.MOVIE,
            title__tmdb_id__isnull=False,
        ).values_list("title__tmdb_id", "rating")
    )
    if not ratings:
        return []

    artifacts = load_recommendation_artifacts()
    import numpy as np
    from scipy.sparse import csr_matrix

    movie_ids = artifacts["movie_ids"]
    collab_positions = artifacts["collab_positions"]
    content_positions = artifacts["content_positions"]
    common_ids = artifacts["common_ids"]

    row_indices, col_indices, values = [], [], []
    rated_tmdb_ids = set()
    liked_content_rows = []

    for tmdb_id, rating in ratings:
        tmdb_id = int(tmdb_id)
        rating = float(rating)
        model_position = collab_positions.get(tmdb_id)
        if model_position is None:
            continue

        row_indices.append(0)
        col_indices.append(model_position)
        values.append(rating)
        rated_tmdb_ids.add(tmdb_id)

        content_position = content_positions.get(tmdb_id)
        if content_position is not None and rating >= 3.5:
            liked_content_rows.append((content_position, rating - 3.0))

    if not values:
        return []

    user_vector = csr_matrix(
        (np.asarray(values, dtype=np.float32), (row_indices, col_indices)),
        shape=(1, len(movie_ids)),
        dtype=np.float32,
    )

    # Project the AVYLEN user's sparse ratings into the trained SVD space.
    user_factors = artifacts["svd"].transform(user_vector)
    collaborative_scores = (
        user_factors @ artifacts["svd"].components_
    ).ravel()

    # Build a weighted content profile from titles the user rated >= 3.5/5.
    content_scores = np.zeros(len(artifacts["metadata"]), dtype=np.float32)
    total_weight = 0.0
    for content_position, weight in liked_content_rows:
        content_scores += (
            artifacts["cosine_sim"][content_position].astype(np.float32) * weight
        )
        total_weight += weight
    if total_weight:
        content_scores /= total_weight

    collab_common = collaborative_scores[artifacts["collab_common_positions"]]
    content_common = content_scores[artifacts["content_common_positions"]]

    candidate_mask = np.asarray(
        [int(movie_id) not in rated_tmdb_ids for movie_id in common_ids],
        dtype=bool,
    )
    candidate_ids = common_ids[candidate_mask]
    if not len(candidate_ids):
        return []

    candidate_collab = collab_common[candidate_mask]
    candidate_content = content_common[candidate_mask]

    normalized_collab = _percentile_scores(candidate_collab)
    normalized_content = _percentile_scores(candidate_content)

    alpha = float(getattr(settings, "AVYLEN_RECOMMENDATION_ALPHA", 0.9))
    alpha = min(max(alpha, 0.0), 1.0)
    hybrid_scores = (
        alpha * normalized_collab + (1.0 - alpha) * normalized_content
    )

    ranked_positions = np.argsort(-hybrid_scores)
    ranked_ids = candidate_ids[ranked_positions]
    return _ordered_published_titles(ranked_ids, limit)



def get_similar_titles(title, limit=6):
    """
    Find similar published AVYLEN movies using cached content
    similarity artifacts. Does not reload the ML pickle.
    """
    if not _ml_artifacts_available():
        return []
    if title.content_type != Title.ContentType.MOVIE:
        return []

    if limit <= 0:
        return []

    artifacts = load_recommendation_artifacts()
    import numpy as np

    indices = artifacts["indices"]
    cosine_sim = artifacts["cosine_sim"]
    metadata = artifacts["metadata"]

    movie_key = title.title.strip().lower()

    if movie_key not in indices.index:
        return []

    idx = int(indices.loc[movie_key])

    scores = np.asarray(cosine_sim[idx]).ravel()
    top_indices = np.argsort(scores)[::-1]

    catalogue = {
        movie.tmdb_id: movie
        for movie in Title.objects.filter(
            content_type=Title.ContentType.MOVIE,
            is_published=True,
            tmdb_id__isnull=False,
        )
    }

    results = []

    for position in top_indices:
        if position == idx:
            continue

        movie_id = int(metadata.iloc[position]["id"])

        if movie_id in catalogue:
            results.append(catalogue[movie_id])

        if len(results) >= limit:
            break

    return results

