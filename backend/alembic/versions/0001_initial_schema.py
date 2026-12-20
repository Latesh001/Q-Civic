"""Initial Q-Civic schema with optional PostGIS spatial column support.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-17
"""
from alembic import op
import sqlalchemy as sa

from app.database import Base
from app import models  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis;")
        op.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name='complaints' AND column_name='geom'
                ) THEN
                    ALTER TABLE complaints ADD COLUMN geom geometry(Point, 4326);
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name='wards' AND column_name='boundary_geom'
                ) THEN
                    ALTER TABLE wards ADD COLUMN boundary_geom geometry(Polygon, 4326);
                END IF;
            END $$;
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
