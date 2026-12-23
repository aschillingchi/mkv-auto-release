"""Make movies.tmdb_id unique per tmdb_type instead of on its own.

TMDB numbers movies and TV shows separately, so movie/1891 and tv/1891 are
different titles and both must fit in the table. No data changes: every row
that satisfied the old rule satisfies the new one.

Downgrade restores the old rule, and fails if a movie and a show that share
an id have been added since.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "202612230000"
down_revision: str | None = "202610200001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The old constraint kept its name from when the table was "films"; look
    # it up rather than assume, so differently built databases migrate too.
    inspector = sa.inspect(op.get_bind())
    for constraint in inspector.get_unique_constraints("movies"):
        if constraint["column_names"] == ["tmdb_id"]:
            op.drop_constraint(constraint["name"], "movies", type_="unique")
    op.create_unique_constraint("uq_movies_tmdb_id_type", "movies", ["tmdb_id", "tmdb_type"])


def downgrade() -> None:
    op.drop_constraint("uq_movies_tmdb_id_type", "movies", type_="unique")
    op.create_unique_constraint("films_tmdb_id_key", "movies", ["tmdb_id"])
