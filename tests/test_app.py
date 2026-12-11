import json
import os
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import requests
import streamlit as st
from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
API_URL = "https://api.themoviedb.org/3/discover/movie"
DETECTIVE = "🕵️ Хочу детектив"
FAMILY = "👨‍👩‍👧 С семьёй"


def api_response(payload=None, status=200):
    response = requests.Response()
    response.url = API_URL
    response.status_code = status
    response.encoding = "utf-8"
    response._content = json.dumps(payload).encode("utf-8")
    return response


class MovieMatchTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("dotenv.load_dotenv"))
        self.enterContext(patch.dict(os.environ, {"TMDB_TOKEN": "mock-token"}))
        self.enterContext(patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError("Тесты должны работать без сети."),
        ))
        self.get = self.enterContext(patch("requests.get"))
        self.image = self.enterContext(patch("streamlit.image", wraps=st.image))
        self.app = AppTest.from_file(str(APP_PATH)).run()
        self.assertFalse(self.app.exception)
        self.get.assert_not_called()

    def search(self, response=None):
        self.get.return_value = response
        self.app.button[0].click().run()
        self.assertFalse(self.app.exception)

    def test_success_and_unchanged_raw_json(self):
        movies = [
            {
                "title": f"Фильм {number}",
                "original_title": f"Movie {number}",
                "vote_average": 7.83,
                "release_date": "2022-01-15",
                "poster_path": "/poster.jpg",
                "genre_ids": [9648],
                "overview": "Краткое описание.",
            }
            for number in range(4)
        ]
        payload = {"results": movies, "page": 1, "total_results": 4}
        self.app.selectbox[0].select(DETECTIVE).run()
        self.app.slider[0].set_value(7.5).run()
        self.app.number_input[0].set_value(2020).run()
        self.app.number_input[1].set_value(2023).run()
        self.search(api_response(payload))

        self.get.assert_called_once()
        self.assertEqual(self.get.call_args.args, (API_URL,))
        kwargs = self.get.call_args.kwargs
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer mock-token")
        self.assertEqual(kwargs["params"], {
            "language": "ru-RU",
            "sort_by": "popularity.desc",
            "include_adult": "false",
            "with_genres": "80|9648|53",
            "vote_average.gte": 7.5,
            "vote_count.gte": 200,
            "primary_release_date.gte": "2020-01-01",
            "primary_release_date.lte": "2023-12-31",
        })
        self.assertEqual(kwargs["timeout"], 10)
        self.assertEqual(len(self.app.subheader), 3)
        self.assertEqual(self.image.call_count, 3)
        self.image.assert_called_with("https://image.tmdb.org/t/p/w500/poster.jpg", width=250)
        self.assertEqual(json.loads(self.app.json[0].value), payload)
        text = " ".join(element.value for element in self.app.markdown)
        self.assertIn("⭐ 7.8 · 2022", text)
        self.assertIn("Почему этот фильм подходит?", text)
        self.assertIn("жанры TMDB — детектив", text)
        self.assertIn("Рейтинг 7.83 при минимуме 7.5", text)
        self.assertIn("Год выпуска 2022 попадает в выбранный период", text)
        self.assertIn("Краткое описание.", text)
        self.assertTrue(any("Оригинальное название — Movie" in item.value for item in self.app.caption))
        self.assertIn("not endorsed or certified by TMDB", self.app.caption[-1].value)

        self.app.slider[0].set_value(8.0).run()
        self.get.assert_called_once()
        self.assertEqual(len(self.app.subheader), 3)
        self.assertIn("предыдущий подбор", self.app.info[0].value)
        text = " ".join(element.value for element in self.app.markdown)
        self.assertIn("при минимуме 7.5", text)

    def test_empty_results(self):
        self.search(api_response({"results": []}))
        self.assertIn("Ничего не найдено", self.app.warning[0].value)
        self.assertEqual(len(self.app.subheader), 0)
        self.assertEqual(json.loads(self.app.json[0].value), {"results": []})

    def test_select_only_current_year(self):
        today = date.today()
        self.assertEqual(self.app.number_input[1].value, today.year)
        self.app.number_input[0].set_value(today.year).run()
        self.search(api_response({"results": []}))
        params = self.get.call_args.kwargs["params"]
        self.assertEqual(params["primary_release_date.gte"], f"{today.year}-01-01")
        self.assertEqual(params["primary_release_date.lte"], today.isoformat())

    def test_reversed_year_range_disables_search(self):
        self.app.number_input[0].set_value(2020).run()
        self.app.number_input[1].set_value(2019).run()
        self.assertTrue(self.app.button[0].proto.disabled)
        self.assertIn("Начальный год", self.app.error[0].value)
        self.get.assert_not_called()

    def test_http_errors(self):
        for status, expected in ((401, "Проверь TMDB_TOKEN"), (429, "Слишком много запросов"), (503, "HTTP 503")):
            with self.subTest(status=status):
                self.search(api_response(status=status))
                self.assertIn(expected, self.app.error[0].value)
        self.assertEqual(self.get.call_count, 3)

    def test_network_error(self):
        self.get.side_effect = requests.exceptions.ConnectionError("offline")
        self.search()
        self.assertIn("Не удалось подключиться", self.app.error[0].value)

    def test_timeout(self):
        self.get.side_effect = requests.exceptions.Timeout()
        self.search()
        self.assertIn("не ответил вовремя", self.app.error[0].value)

    def test_missing_token(self):
        with patch.dict(os.environ, {"TMDB_TOKEN": ""}):
            self.search()
        self.assertIn("Не найден TMDB_TOKEN", self.app.error[0].value)
        self.get.assert_not_called()

    def test_invalid_json_and_missing_results(self):
        response = api_response()
        response._content = b"<html>"
        self.search(response)
        self.assertIn("прочитать как JSON", self.app.error[0].value)
        self.search(api_response({"results": None}))
        self.assertIn("список results", self.app.error[0].value)

    def test_missing_poster_date_rating_and_overview(self):
        self.search(api_response({"results": [
            {"title": "Без полей"},
            {"title": "Пустая дата", "release_date": "", "poster_path": None},
            {"title": "Нулевая дата", "release_date": None, "vote_average": None},
        ]}))
        text = " ".join(element.value for element in self.app.markdown)
        self.assertEqual(len(self.app.subheader), 3)
        self.image.assert_not_called()
        self.assertEqual(text.count("нет оценки · год неизвестен"), 3)
        self.assertEqual(text.count("Описание отсутствует."), 3)

    def test_family_genres_override_mood(self):
        self.app.selectbox[0].select(DETECTIVE).run()
        self.app.radio[0].set_value(FAMILY).run()
        self.search(api_response({"results": [{"title": "Анимация", "genre_ids": [16]}]}))
        self.assertEqual(self.get.call_args.kwargs["params"]["with_genres"], "10751|16")
        text = " ".join(element.value for element in self.app.markdown)
        self.assertIn("для семейного просмотра использован фильтр", text.lower())
        self.assertIn("жанры TMDB — мультфильм", text)

    def test_surprise_updates_widgets_and_searches_once(self):
        self.get.return_value = api_response({"results": []})

        # Патчим выбор только на время нажатия и фиксируем все четыре значения.
        with patch("random.choice", side_effect=[DETECTIVE, FAMILY]), patch(
            "random.randint", side_effect=[66, 2004, date.today().year]
        ):
            self.app.button[1].click().run()
        self.assertFalse(self.app.exception)
        self.get.assert_called_once()
        self.assertEqual(self.app.selectbox[0].value, DETECTIVE)
        self.assertEqual(self.app.radio[0].value, FAMILY)
        self.assertAlmostEqual(self.app.slider[0].value, 6.6)
        self.assertEqual(self.app.number_input[0].value, 2004)
        self.assertEqual(self.app.number_input[1].value, date.today().year)
        params = self.get.call_args.kwargs["params"]
        self.assertEqual(params["with_genres"], "10751|16")
        self.assertAlmostEqual(params["vote_average.gte"], 6.6)
        self.assertEqual(params["primary_release_date.gte"], "2004-01-01")
        self.assertEqual(params["primary_release_date.lte"], date.today().isoformat())
