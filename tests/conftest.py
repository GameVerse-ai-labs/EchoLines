import os

import pytest

from backend import db


@pytest.fixture(autouse=True)
def clean_database(request):
    if request.node.get_closest_marker("nodb"):
        yield
        return
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL must point at Postgres")
    db.init_db()
    db.reset_scores()
    yield
    db.reset_scores()
