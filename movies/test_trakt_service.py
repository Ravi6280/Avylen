from unittest.mock import patch

import requests
from django.test import SimpleTestCase

from movies.services.trakt import TraktAPIError, TraktClient


class SeasonEpisodesTests(SimpleTestCase):
    def setUp(self):
        self.client = TraktClient(client_id="test-client")

    def test_endpoint_and_response(self):
        episodes = [{"number": 1, "title": "Pilot"}]
        with patch.object(self.client, "_get", return_value=episodes) as get:
            self.assertEqual(self.client.get_season_episodes(1388, 1), episodes)
        get.assert_called_once_with("/shows/1388/seasons/1", params={"extended": "full"})

    def test_season_zero(self):
        with patch.object(self.client, "_get", return_value=[]) as get:
            self.assertEqual(self.client.get_season_episodes("1388", 0), [])
        get.assert_called_once_with("/shows/1388/seasons/0", params={"extended": "full"})

    def test_invalid_seasons(self):
        for season in (-1, "invalid"):
            with self.subTest(season=season), patch.object(self.client, "_get") as get:
                with self.assertRaises(ValueError):
                    self.client.get_season_episodes(1388, season)
                get.assert_not_called()

    def test_invalid_identifiers(self):
        for identifier in ("", "abc", "1/2", None):
            with self.subTest(identifier=identifier), patch.object(self.client, "_get") as get:
                with self.assertRaises(ValueError):
                    self.client.get_season_episodes(identifier, 1)
                get.assert_not_called()

    def test_unexpected_response(self):
        for response in ({}, None, "episodes"):
            with self.subTest(response=response), patch.object(self.client, "_get", return_value=response):
                with self.assertRaisesMessage(TraktAPIError, "Unexpected season episodes response."):
                    self.client.get_season_episodes(1388, 1)

    def test_api_failure(self):
        with patch.object(self.client.session, "get", side_effect=requests.Timeout):
            with self.assertRaisesMessage(TraktAPIError, "Trakt request timed out."):
                self.client.get_season_episodes(1388, 1)
