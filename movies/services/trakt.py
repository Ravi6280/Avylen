import os
import requests


class TraktAPIError(Exception):
    """Raised when a Trakt API request fails."""


class TraktClient:
    BASE_URL = "https://api.trakt.tv"

    def __init__(self, client_id=None):
        self.client_id = client_id or os.getenv("TRAKT_CLIENT_ID", "")

        if not self.client_id.strip():
            raise TraktAPIError(
                "TRAKT_CLIENT_ID is missing. Check your .env file."
            )

        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            "trakt-api-version": "2",
            "trakt-api-key": self.client_id.strip(),
            "User-Agent": "AVYLEN/0.1",
        })

    def _get(self, endpoint, params=None):
        try:
            response = self.session.get(
                f"{self.BASE_URL}{endpoint}",
                params=params,
                timeout=20,
            )
            response.raise_for_status()
            return response.json()

        except requests.Timeout as exc:
            raise TraktAPIError("Trakt request timed out.") from exc
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            if status == 401:
                message = "Trakt rejected the Client ID."
            elif status == 429:
                message = "Trakt rate limit reached. Try again later."
            elif status == 404:
                message = "The requested Trakt title was not found."
            else:
                message = f"Trakt returned HTTP {status}."
            raise TraktAPIError(message) from exc
        except requests.RequestException as exc:
            raise TraktAPIError(f"Could not connect to Trakt: {exc}") from exc
        except ValueError as exc:
            raise TraktAPIError("Trakt returned invalid JSON.") from exc

    def search(self, query, media_type="movie", limit=5):
        if media_type not in ("movie", "show"):
            raise ValueError("media_type must be movie or show.")

        query = query.strip()
        if not query:
            raise ValueError("Search query cannot be empty.")

        limit = max(1, min(int(limit), 10))
        data = self._get(
            f"/search/{media_type}",
            params={"query": query, "limit": limit},
        )

        if not isinstance(data, list):
            raise TraktAPIError("Unexpected search response format.")

        return data

    def get_movie(self, trakt_id):
        if not str(trakt_id).isdigit():
            raise ValueError("Trakt movie ID must be numeric.")

        data = self._get(
            f"/movies/{trakt_id}",
            params={"extended": "full"},
        )

        if not isinstance(data, dict):
            raise TraktAPIError("Unexpected movie details response.")

        return data

    def get_show(self, trakt_id):
        if not str(trakt_id).isdigit():
            raise ValueError("Trakt show ID must be numeric.")

        data = self._get(
            f"/shows/{trakt_id}",
            params={"extended": "full"},
        )

        if not isinstance(data, dict):
            raise TraktAPIError("Unexpected show details response.")

        return data

    def get_show_seasons(self, trakt_id):
        if not str(trakt_id).isdigit():
            raise ValueError("Trakt show ID must be numeric.")

        data = self._get(
            f"/shows/{trakt_id}/seasons",
            params={"extended": "full"},
        )

        if not isinstance(data, list):
            raise TraktAPIError("Unexpected show seasons response.")

        return data

    def get_season_episodes(self, trakt_id, season_number):
        if not str(trakt_id).isdigit():
            raise ValueError("Trakt show ID must be numeric.")

        if int(season_number) < 0:
            raise ValueError("Season number cannot be negative.")

        data = self._get(
            f"/shows/{trakt_id}/seasons/{season_number}",
            params={"extended": "full"},
        )

        if not isinstance(data, list):
            raise TraktAPIError("Unexpected season episodes response.")

        return data
