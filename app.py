import os
import random
from datetime import date
from pathlib import Path

import requests
import streamlit as st
from dotenv import load_dotenv


API_URL = "https://api.themoviedb.org/3/discover/movie"
POSTER_BASE = "https://image.tmdb.org/t/p/w500"
TIMEOUT = 10

MOODS = {
    "😂 Хочу посмеяться": "35",
    "😱 Хочу страшное": "27|53",
    "❤️ Хочу романтику": "10749",
    "🚀 Хочу приключения": "12|28",
    "🤯 Хочу подумать": "18|9648|878",
    "😌 Что-нибудь лёгкое": "35|10751|16",
    "🕵️ Хочу детектив": "80|9648|53",
}
FAMILY = "👨‍👩‍👧 С семьёй"
COMPANIES = ["👤 Один / одна", "❤️ Вдвоём", FAMILY, "🎉 С друзьями"]
GENRE_NAMES = {
    12: "приключения",
    16: "мультфильм",
    18: "драма",
    27: "ужасы",
    28: "боевик",
    35: "комедия",
    53: "триллер",
    80: "криминал",
    878: "фантастика",
    9648: "детектив",
    10749: "мелодрама",
    10751: "семейный",
}
MIN_RATING, MAX_RATING = 5.0, 9.0
MIN_YEAR = 1980


def selected_genres(mood, company):
    return "10751|16" if company == FAMILY else MOODS[mood]


def get_movies(mood, company, min_rating, year_from, year_to=None):
    load_dotenv(Path(__file__).with_name(".env"))
    token = os.getenv("TMDB_TOKEN", "").strip()
    if not token:
        raise ValueError("Не найден TMDB_TOKEN в файле .env.")

    headers = {
        "Authorization": f"Bearer {token}",
        "accept": "application/json",
    }
    today = date.today()
    end_date = today if year_to is None else min(date(year_to, 12, 31), today)
    params = {
        "language": "ru-RU",
        "sort_by": "popularity.desc",
        "include_adult": "false",
        "with_genres": selected_genres(mood, company),
        "vote_average.gte": min_rating,
        "vote_count.gte": 200,
        "primary_release_date.gte": f"{year_from}-01-01",
        "primary_release_date.lte": end_date.isoformat(),
    }

    response = requests.get(API_URL, headers=headers, params=params, timeout=TIMEOUT)
    response.raise_for_status()
    try:
        data = response.json()
    except ValueError:
        raise ValueError("TMDB вернул ответ, который не удалось прочитать как JSON.") from None

    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list) or not all(isinstance(movie, dict) for movie in results):
        raise ValueError("В ответе TMDB отсутствует корректный список results.")
    movies = random.sample(results, k=min(3, len(results)))
    return movies, data


def release_year(movie):
    year = (movie.get("release_date") or "")[:4]
    return int(year) if len(year) == 4 and year.isdecimal() else None


def why_it_matches(movie, mood, company, min_rating, year_from, year_to):
    genre_ids = movie.get("genre_ids") or []
    requested_ids = map(int, selected_genres(mood, company).split("|"))
    matched = [GENRE_NAMES[genre_id] for genre_id in requested_ids if genre_id in genre_ids]
    if company == FAMILY:
        reasons = ["Для семейного просмотра использован фильтр «семейный или мультфильм»"]
    else:
        reasons = [f"Настроение «{mood}» определило жанровый фильтр"]
    if matched:
        reasons.append(f"Совпавшие жанры TMDB — {', '.join(matched)}")

    rating = movie.get("vote_average")
    if rating is not None and rating >= min_rating:
        reasons.append(f"Рейтинг {rating:g} при минимуме {min_rating:g}")
    year = release_year(movie)
    if year is not None and year_from <= year <= year_to:
        reasons.append(f"Год выпуска {year} попадает в выбранный период")
    return ". ".join(reasons) + "."


def render_movie(movie, filters):
    poster_path = movie.get("poster_path")
    if poster_path:
        st.image(POSTER_BASE + poster_path, width=250)

    st.subheader(movie.get("title") or "Без названия")
    rating = movie.get("vote_average")
    rating_text = f"{rating:.1f}" if rating is not None else "нет оценки"
    year = release_year(movie)
    st.write(f"⭐ {rating_text} · {year if year is not None else 'год неизвестен'}")
    original_title = movie.get("original_title") or "не указано"
    st.caption(f"Оригинальное название — {original_title}")
    st.write(movie.get("overview") or "Описание отсутствует.")

    st.markdown("**Почему этот фильм подходит?**")
    st.write(why_it_matches(movie, *filters))


def randomize_filters():
    # Диапазоны внутри виджетов оставляют шанс получить достаточно фильмов.
    st.session_state.mood = random.choice(list(MOODS))
    st.session_state.company = random.choice(COMPANIES)
    st.session_state.min_rating = random.randint(int(MIN_RATING * 10), 75) / 10
    current_year = date.today().year
    recent_year = max(MIN_YEAR, current_year - 5)
    st.session_state.year_from = random.randint(MIN_YEAR, recent_year)
    st.session_state.year_to = random.randint(recent_year, current_year)


def main():
    st.set_page_config(page_title="MovieMatch", page_icon="🎬", layout="wide")
    st.title("🎬 MovieMatch")
    st.write("Выбери настроение — получи фильмы из реального API.")

    mood = st.selectbox("Какое настроение?", list(MOODS), key="mood")
    company = st.radio("С кем смотрим?", COMPANIES, horizontal=True, key="company")
    min_rating = st.slider(
        "Минимальный рейтинг", MIN_RATING, MAX_RATING, 7.0, 0.1, key="min_rating"
    )
    current_year = date.today().year
    start_column, end_column = st.columns(2)
    year_from = start_column.number_input(
        "С какого года", MIN_YEAR, current_year, 2010, 1, key="year_from"
    )
    year_to = end_column.number_input(
        "По какой год включительно", MIN_YEAR, current_year, current_year, 1, key="year_to"
    )
    filters = (mood, company, min_rating, year_from, year_to)
    invalid_range = year_from > year_to
    if invalid_range:
        st.error("Начальный год должен быть меньше конечного или совпадать с ним.")

    search_column, surprise_column = st.columns(2)
    search = search_column.button("🎬 Подобрать фильмы", type="primary", disabled=invalid_range)
    surprise = surprise_column.button("🎲 Удиви меня", on_click=randomize_filters)

    if search or surprise:
        st.session_state.pop("last_result", None)
        try:
            movies, raw_data = get_movies(*filters)
        except requests.exceptions.HTTPError as error:
            status = error.response.status_code
            if status == 401:
                st.error("Ошибка 401. Проверь TMDB_TOKEN.")
            elif status == 429:
                st.error("Ошибка 429. Слишком много запросов. Попробуй позже.")
            else:
                st.error(f"API вернул ошибку HTTP {status}.")
        except requests.exceptions.Timeout:
            st.error("TMDB не ответил вовремя. Попробуй ещё раз.")
        except requests.exceptions.RequestException:
            st.error("Не удалось подключиться к TMDB. Проверь интернет и попробуй ещё раз.")
        except ValueError as error:
            st.error(str(error))
        else:
            st.session_state.last_result = (filters, movies, raw_data)

    if "last_result" in st.session_state:
        applied_filters, movies, raw_data = st.session_state.last_result
        if filters != applied_filters:
            st.info("Показан предыдущий подбор. Нажми «Подобрать фильмы», чтобы применить фильтры.")
        if not movies:
            st.warning("Ничего не найдено. Попробуй снизить рейтинг или изменить фильтры.")
        else:
            if len(movies) < 3:
                st.info(f"TMDB вернул меньше трёх фильмов ({len(movies)}). Попробуй расширить фильтры.")
            for column, movie in zip(st.columns(len(movies)), movies):
                with column:
                    render_movie(movie, applied_filters)

        with st.expander("🔍 Посмотреть сырой ответ API"):
            st.json(raw_data)

    st.divider()
    st.caption("This product uses the TMDB API but is not endorsed or certified by TMDB.")


if __name__ == "__main__":
    main()
