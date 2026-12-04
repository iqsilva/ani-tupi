"""Tests for AnimesDigital scraper fallback logging behavior."""

import logging
from unittest.mock import MagicMock, patch

from scrapers.core.http import FetchError
from scrapers.plugins.animesdigital import AnimesDigital


def _html_response(html: str):
    from scrapling.parser import Selector

    return Selector(html)


SERIES_PAGE_HTML = """
<html><body>
  <div class="itens_ep">
    <div class="item_ep b_flex">
      <a href="https://animesdigital.org/video/a/135463/" class="b_flex">
        <div class="dados b_flex b_align_center b_space_between">
          <div class="left">
            <div class="title_anime">Tadaima Ojamasaremasu! Episódio 01</div>
          </div>
        </div>
      </a>
    </div>
    <div class="item_ep b_flex">
      <a href="https://animesdigital.org/video/a/135726/" class="b_flex">
        <div class="dados b_flex b_align_center b_space_between">
          <div class="left">
            <div class="title_anime">Tadaima Ojamasaremasu! Episódio 02</div>
          </div>
        </div>
      </a>
    </div>
    <div class="item_ep b_flex">
      <a href="https://animesdigital.org/video/a/999999/" class="b_flex">
        <div class="dados b_flex b_align_center b_space_between">
          <div class="left">
            <div class="title_anime">Tadaima Ojamasaremasu! Episódio 13.5</div>
          </div>
        </div>
      </a>
    </div>
  </div>
</body></html>
"""


class TestAnimesDigitalFallbackLogging:
    def setup_method(self):
        self.scraper = AnimesDigital()

    @patch("scrapers.plugins.animesdigital.fetch")
    def test_homepage_http_error_returns_empty_without_warning(self, mock_get, caplog):
        mock_get.side_effect = FetchError(
            "HTTP 500 for https://animesdigital.org/home", status=500
        )

        with caplog.at_level(logging.WARNING):
            result = self.scraper.search_homepage_incremental("Liar Game")

        assert result == []
        assert "Error searching AnimesDigital homepage" not in caplog.text

    @patch.object(AnimesDigital, "search_homepage_incremental", return_value=[])
    @patch.object(AnimesDigital, "_scrape_series_page")
    @patch("scrapers.plugins.animesdigital.rep")
    def test_search_episodes_uses_silent_fallback_logs(
        self, mock_rep, mock_scrape_series_page, mock_homepage_search, caplog
    ):
        mock_rep.anime_episodes_urls.get.return_value = []

        with caplog.at_level(logging.WARNING):
            self.scraper.search_episodes(
                "Liar Game", "https://animesdigital.org/anime/a/liar-game", None
            )

        assert "No episodes found for 'Liar Game' in series page scraping" not in caplog.text
        assert (
            "No episodes found for 'Liar Game' even with DynamicFetcher scraping" not in caplog.text
        )
        mock_scrape_series_page.assert_called_once()
        mock_homepage_search.assert_called_once_with("Liar Game", audio_type="legendado")

    @patch("scrapers.plugins.animesdigital.rep")
    @patch("scrapers.plugins.animesdigital.fetch")
    def test_scrape_series_page_uses_static_html_and_appends_odr(self, mock_get, mock_rep):
        mock_get.return_value = _html_response(SERIES_PAGE_HTML)

        self.scraper._scrape_series_page(
            "Tadaima Ojamasaremasu!",
            "https://animesdigital.org/anime/a/tadaima-ojamasaremasu-todos-episodios",
        )

        assert mock_get.call_count == 1
        assert (
            mock_get.call_args.args[0]
            == "https://animesdigital.org/anime/a/tadaima-ojamasaremasu-todos-episodios?odr=1"
        )
        mock_rep.add_episode_list.assert_called_once_with(
            "Tadaima Ojamasaremasu!",
            [
                "Tadaima Ojamasaremasu! Episódio 01",
                "Tadaima Ojamasaremasu! Episódio 02",
            ],
            [
                "https://animesdigital.org/video/a/135463/",
                "https://animesdigital.org/video/a/135726/",
            ],
            "animesdigital",
        )

    @patch("scrapers.plugins.animesdigital.rep")
    @patch("scrapers.plugins.animesdigital.fetch")
    def test_scrape_series_page_preserves_existing_query_string(self, mock_get, mock_rep):
        mock_get.return_value = _html_response("<html></html>")

        self.scraper._scrape_series_page(
            "Tadaima Ojamasaremasu!",
            "https://animesdigital.org/anime/a/tadaima-ojamasaremasu-todos-episodios?foo=bar",
        )

        assert (
            mock_get.call_args.args[0]
            == "https://animesdigital.org/anime/a/tadaima-ojamasaremasu-todos-episodios?foo=bar&odr=1"
        )
        mock_rep.add_episode_list.assert_not_called()


IFRAME_PLAYER_HTML = """
<html><body>
  <iframe src="https://api.anivideo.net/player/embed/abc123"></iframe>
</body></html>
"""


class TestAnimesDigitalPlayerSrc:
    def setup_method(self):
        self.scraper = AnimesDigital()

    @patch("scrapers.plugins.animesdigital.fetch")
    def test_search_player_src_extracts_iframe_url(self, mock_get):
        mock_get.return_value = _html_response(IFRAME_PLAYER_HTML)
        container = []
        event = MagicMock()
        event.is_set.return_value = False

        self.scraper.search_player_src(
            "https://animesdigital.org/video/a/135463/", container, event
        )

        assert container == ["https://api.anivideo.net/player/embed/abc123"]


# Real markup (trimmed) from animesdigital.org/video/a/139869/ and its Blogspot post.
BG_PLAYER_EPISODE_HTML = """
<html><body>
  <iframe class="metaframe rptss no-lazy" src="https://api.anivideo.net/cdn/v1.2-BP8IUue9bUH5l7AD?i=x"></iframe>
  <iframe class="metaframe rptss no-lazy" src="https://animesdigital.org/aHR0cHM6Ly9idWxib3JuLmJsb2dzcG90LmNvbS8yMDI2LzEwL2JsYWNrLWMtMi5odG1s/2/bg.mp4?p=2&q=QmxhY2s&nocache1796386577"></iframe>
</body></html>
"""

BLOGSPOT_POST_HTML = """
<html><body><div class="post-body">
<p>0Ep01</p><iframe class="b-hbp-video" src="https://www.blogger.com/video.g?token=TOKEN_EP1&amp;origin=bulborn.blogspot.com"></iframe>
1Ep02<iframe class="b-hbp-video" src="https://www.blogger.com/video.g?token=TOKEN_EP2&amp;origin=bulborn.blogspot.com"></iframe>
2Ep03<iframe class="b-hbp-video" src="https://www.blogger.com/video.g?token=TOKEN_EP3&amp;origin=bulborn.blogspot.com"></iframe>
</div></body></html>
"""


class TestAnimesDigitalBgPlayer:
    def setup_method(self):
        self.scraper = AnimesDigital()

    @patch("scrapers.plugins.animesdigital.resolve_blogger_streams")
    @patch("scrapers.plugins.animesdigital.fetch")
    def test_resolves_blogspot_embed_by_episode_index(self, mock_get, mock_resolve):
        def _fake_fetch(url, **_kwargs):
            if "bulborn.blogspot.com" in url:
                return _html_response(BLOGSPOT_POST_HTML)
            return _html_response(BG_PLAYER_EPISODE_HTML)

        mock_get.side_effect = _fake_fetch
        mock_resolve.return_value = [
            "https://rr1.googlevideo.com/videoplayback?itag=22",
            "https://rr1.googlevideo.com/videoplayback?itag=18",
        ]
        container: list = []

        self.scraper.search_player_src(
            "https://animesdigital.org/video/a/139869/", container, MagicMock()
        )

        assert mock_get.call_args_list[1].args[0] == (
            "https://bulborn.blogspot.com/2026/10/black-c-2.html"
        )
        mock_resolve.assert_called_once_with("TOKEN_EP3")
        assert container == mock_resolve.return_value

    @patch("scrapers.plugins.animesdigital.resolve_blogger_streams")
    @patch("scrapers.plugins.animesdigital.fetch")
    def test_unresolvable_bg_player_is_not_offered_to_player(self, mock_get, mock_resolve):
        def _fake_fetch(url, **_kwargs):
            if "bulborn.blogspot.com" in url:
                raise FetchError("HTTP 403", status=403, url=url)
            return _html_response(BG_PLAYER_EPISODE_HTML)

        mock_get.side_effect = _fake_fetch
        container: list = []

        self.scraper.search_player_src(
            "https://animesdigital.org/video/a/139869/", container, MagicMock()
        )

        mock_resolve.assert_not_called()
        assert container == ["https://api.anivideo.net/cdn/v1.2-BP8IUue9bUH5l7AD?i=x"]
        assert not any("bg.mp4" in url for url in container)
