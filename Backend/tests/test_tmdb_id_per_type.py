"""TMDB numbers movies and TV shows separately: movie/1891 is The Empire
Strikes Back, tv/1891 is Rome. Looking a title up by id alone linked Rome
discs to the film and switched them from Series to Movie."""
import pytest
from fastapi.testclient import TestClient

from api import crud, models
from api.main import app

EMPIRE = {"name": "The Empire Strikes Back", "production_year": 1980, "tmdb_id": "1891", "tmdb_type": "movie"}
ROME = {"name": "Rome", "production_year": 2005, "tmdb_id": "1891", "tmdb_type": "tv"}


@pytest.fixture
def client(test_db, monkeypatch):
    from api import main as api_main
    from api.routers import movies as movies_router

    monkeypatch.setattr(api_main, "_check_db_ready", lambda: (True, None))

    def override_get_db():
        session = test_db()
        try:
            yield session
        finally:
            session.close()

    from api import database
    for dep in (database.get_db, movies_router.get_db):
        app.dependency_overrides[dep] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def empire_id(test_db):
    with test_db() as db:
        movie = models.Movie(**EMPIRE)
        db.add(movie)
        db.commit()
        return movie.id


@pytest.fixture
def scrape(monkeypatch):
    def fake(tmdb_id, tmdb_type=None, **_kwargs):
        return {**(ROME if tmdb_type == "tv" else EMPIRE), "cover_url": None}

    monkeypatch.setattr("api.routers.movies.fetch_tmdb_metadata_for_id", fake)
    monkeypatch.setattr("api.crud.fetch_tmdb_metadata_for_id", fake)


def test_pasting_series_url_does_not_return_the_movie(client, empire_id, scrape):
    resp = client.post("/movies/lookup", json={"tmdb_url": "https://www.themoviedb.org/tv/1891-rome"})
    assert resp.status_code == 200, resp.text
    assert (resp.json()["name"], resp.json()["tmdb_type"]) == ("Rome", "tv")


def test_linking_series_to_disc_keeps_it_a_series(client, test_db, empire_id):
    with test_db() as db:
        disc_id = crud.persist_disc_scan_with_discdb(
            db, "hash-rome", {"info_title": "ROME_S1_DISC1", "disc_hash": "hash-rome"}
        ).id

    ids = []
    for _ in range(2):  # the second call must reuse the new row
        resp = client.post(f"/discs/{disc_id}/movies", json=ROME)
        assert resp.status_code == 200, resp.text
        ids.append(resp.json()["movie"]["id"])
        assert resp.json()["movie"]["name"] == "Rome"
    assert ids[0] == ids[1] != empire_id

    with test_db() as db:
        draft = db.get(models.Disc, disc_id).label_draft
        assert (draft["movie_id"], draft["group_type"]) == (ids[0], "series")
        assert db.query(models.Movie).count() == 2


def test_create_and_update_reject_only_same_type_duplicates(client, empire_id):
    rome = client.post("/movies", json=ROME)
    assert rome.status_code == 200, rome.text
    assert client.post("/movies", json=ROME).status_code == 400
    # Changing only the type would collide with the film.
    resp = client.patch(f"/movies/{rome.json()['id']}", json={"tmdb_type": "movie"})
    assert resp.status_code == 400


@pytest.mark.parametrize("hint", [{"tmdb_type": "tv"}, {"title_type": "Series"}, {"group_type": "series"}])
def test_discdb_series_does_not_reuse_the_movie(test_db, empire_id, monkeypatch, hint):
    monkeypatch.setattr("api.crud.fetch_tmdb_metadata_for_id", lambda *a, **k: {**ROME, "cover_url": None})
    with test_db() as db:
        movie_id = crud._ensure_movie_from_discdb(db, {"tmdb_id": 1891, **hint})
        assert movie_id != empire_id
        assert db.get(models.Movie, movie_id).name == "Rome"


@pytest.mark.parametrize("hint", [{}, {"group_type": "movie"}])
def test_unknown_type_still_reuses_the_only_match(test_db, hint):
    with test_db() as db:
        rome = models.Movie(**ROME)
        db.add(rome)
        db.commit()
        assert crud._ensure_movie_from_discdb(db, {"tmdb_id": "1891", **hint}) == rome.id


def test_row_without_a_type_still_matches(test_db):
    with test_db() as db:
        old = models.Movie(name="Rome", tmdb_id="1891")
        db.add(old)
        db.commit()
        assert crud.find_movie_by_tmdb(db, "1891", "tv").id == old.id
