"""
AVYLEN hybrid TV-series recommendation engine.

Uses metadata similarity, user ratings and watchlist activity.
This engine is independent of the MovieLens movie recommender.
"""


from movies.models import Title, UserRating, WatchlistItem


def _series_features(series):
    genres = " ".join(series.genres.values_list("name", flat=True))
    tags = " ".join(series.tags.values_list("name", flat=True))

    return " ".join([
        series.title or "",
        series.tagline or "",
        series.description or "",
        genres,
        tags,
        series.original_language or "",
        series.origin_country or "",
        series.status or "",
    ])


def _build_series_similarity(series_list):
    """
    Build a content similarity matrix for the current published catalogue.
    The title is included so records with sparse metadata remain usable.
    """
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    documents = [_series_features(series) for series in series_list]

    vectorizer = TfidfVectorizer(
        stop_words="english",
        ngram_range=(1, 2),
        sublinear_tf=True,
    )

    try:
        matrix = vectorizer.fit_transform(documents)
    except ValueError:
        # Extremely sparse catalogues still get deterministic title matching.
        documents = [
            (series.title or "series") + " series"
            for series in series_list
        ]
        matrix = vectorizer.fit_transform(documents)

    return cosine_similarity(matrix)


def _popularity_scores(series_list):
    import numpy as np
    if not series_list:
        return np.asarray([], dtype=float)

    ratings = np.asarray(
        [float(item.average_rating or 0) for item in series_list],
        dtype=float,
    )

    return np.clip(ratings / 5.0, 0.0, 1.0)


def get_series_recommendations(user=None, limit=12, exclude_title_id=None):
    """
    Return hybrid series recommendations.

    Signals:
    - Series metadata similarity.
    - High user ratings as positive preferences.
    - Low user ratings as negative preferences.
    - Watchlist entries as weaker positive preferences.
    - Average rating as a small popularity signal.

    Users without series activity receive popular published series.
    Previously rated and watchlisted series are excluded from results.
    """
    if limit <= 0:
        return []

    series_list = list(
        Title.objects.filter(
            content_type=Title.ContentType.SERIES,
            is_published=True,
        ).prefetch_related("genres", "tags")
    )

    if not series_list:
        return []

    if exclude_title_id is not None:
        series_list = [
            item for item in series_list
            if item.pk != exclude_title_id
        ]

    if not series_list:
        return []

    popularity = _popularity_scores(series_list)

    if not user or not user.is_authenticated:
        ranked = sorted(
            zip(series_list, popularity),
            key=lambda pair: (pair[1], pair[0].title.lower()),
            reverse=True,
        )
        return [item for item, _ in ranked[:limit]]

    ratings = list(
        UserRating.objects.filter(
            user=user,
            title__content_type=Title.ContentType.SERIES,
            title__is_published=True,
        ).select_related("title")
    )

    watchlisted_ids = set(
        WatchlistItem.objects.filter(
            user=user,
            title__content_type=Title.ContentType.SERIES,
            title__is_published=True,
        ).values_list("title_id", flat=True)
    )

    rated_ids = {rating.title_id for rating in ratings}
    interacted_ids = rated_ids | watchlisted_ids

    if not interacted_ids:
        ranked = sorted(
            zip(series_list, popularity),
            key=lambda pair: (pair[1], pair[0].title.lower()),
            reverse=True,
        )
        return [item for item, _ in ranked[:limit]]

    similarity = _build_series_similarity(series_list)
    positions = {
        item.pk: position
        for position, item in enumerate(series_list)
    }

    positive_preferences = []
    negative_preferences = []

    for rating in ratings:
        position = positions.get(rating.title_id)
        if position is None:
            continue

        value = float(rating.rating)

        if value >= 3.5:
            positive_preferences.append((position, value - 3.0))
        elif value <= 2.5:
            negative_preferences.append((position, 3.0 - value))

    # Watchlist activity is a positive signal, but weaker than a high rating.
    rated_positions = {positions[r.title_id] for r in ratings if r.title_id in positions}

    for title_id in watchlisted_ids:
        position = positions.get(title_id)
        if position is not None and position not in rated_positions:
            positive_preferences.append((position, 1.25))

    positive_total = sum(weight for _, weight in positive_preferences)
    negative_total = sum(weight for _, weight in negative_preferences)

    scores = []

    for position, candidate in enumerate(series_list):
        if candidate.pk in interacted_ids:
            continue

        if exclude_title_id is not None and candidate.pk == exclude_title_id:
            continue

        positive_score = 0.0
        negative_score = 0.0

        if positive_total:
            positive_score = sum(
                similarity[position, liked_position] * weight
                for liked_position, weight in positive_preferences
            ) / positive_total

        if negative_total:
            negative_score = sum(
                similarity[position, disliked_position] * weight
                for disliked_position, weight in negative_preferences
            ) / negative_total

        affinity = positive_score - (0.35 * negative_score)

        # Content preference is the primary signal; popularity is secondary.
        final_score = (0.85 * affinity) + (0.15 * popularity[position])

        scores.append((candidate, final_score))

    scores.sort(
        key=lambda pair: (pair[1], float(pair[0].average_rating or 0), pair[0].title.lower()),
        reverse=True,
    )

    return [item for item, _ in scores[:limit]]


def get_similar_series(title, limit=6):
    """Find similar published series using metadata similarity."""
    if limit <= 0 or title.content_type != Title.ContentType.SERIES:
        return []

    series_list = list(
        Title.objects.filter(
            content_type=Title.ContentType.SERIES,
            is_published=True,
        ).exclude(pk=title.pk).prefetch_related("genres", "tags")
    )

    if not series_list:
        return []

    catalogue = [title] + series_list
    similarity = _build_series_similarity(catalogue)

    target_scores = similarity[0, 1:]

    ranked_positions = sorted(
        range(len(series_list)),
        key=lambda position: (
            target_scores[position],
            float(series_list[position].average_rating or 0),
            series_list[position].title.lower(),
        ),
        reverse=True,
    )

    return [series_list[position] for position in ranked_positions[:limit]]
