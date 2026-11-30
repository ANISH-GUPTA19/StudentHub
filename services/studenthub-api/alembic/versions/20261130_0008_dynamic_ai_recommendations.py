"""dynamic ai recommendations, mess/roommate metadata, and chat sessions

Revision ID: 20261130_0008
Revises: 20261127_0007
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261130_0008"
down_revision: Union[str, Sequence[str], None] = "20261127_0007"
branch_labels: Union[str, Sequence[str], None] = None
dependencies: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("roommate_profiles", sa.Column("cleanliness", sa.String(length=64), nullable=False, server_default="Clean"))
    op.add_column("roommate_profiles", sa.Column("lifestyle", sa.String(length=255), nullable=False, server_default=""))
    op.add_column("roommate_profiles", sa.Column("preferred_location", sa.String(length=160), nullable=False, server_default=""))
    op.add_column("roommate_profiles", sa.Column("bio", sa.String(length=500), nullable=False, server_default=""))

    op.add_column("mess_plans", sa.Column("area", sa.String(length=160), nullable=False, server_default="North Campus"))
    op.add_column("mess_plans", sa.Column("location", sa.String(length=160), nullable=False, server_default="North Campus"))
    op.add_column("mess_plans", sa.Column("city", sa.String(length=120), nullable=False, server_default=""))
    op.add_column("mess_plans", sa.Column("diet_type", sa.String(length=32), nullable=False, server_default="Vegetarian"))
    op.add_column("mess_plans", sa.Column("monthly_cost", sa.Float(), nullable=False, server_default="2800"))
    op.add_column("mess_plans", sa.Column("meal_options", sa.String(length=255), nullable=False, server_default="Breakfast|Lunch|Dinner"))
    op.add_column("mess_plans", sa.Column("distance_km", sa.Float(), nullable=False, server_default="0.8"))
    op.add_column("mess_plans", sa.Column("rating", sa.Float(), nullable=False, server_default="4.5"))
    op.add_column("mess_plans", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))

    op.add_column("hostels", sa.Column("city", sa.String(length=120), nullable=False, server_default=""))
    op.add_column("hostels", sa.Column("campus_landmark", sa.String(length=160), nullable=False, server_default=""))
    op.add_column("hostels", sa.Column("distance_km", sa.Float(), nullable=False, server_default="1.5"))
    op.add_column("hostels", sa.Column("safety_score", sa.Integer(), nullable=False, server_default="80"))
    op.add_column("hostels", sa.Column("safety_features", sa.String(length=500), nullable=False, server_default=""))
    op.add_column("hostels", sa.Column("transport_cost", sa.Float(), nullable=False, server_default="1200"))
    op.create_index("ix_hostels_city", "hostels", ["city"], unique=False)

    op.create_table(
        "ai_chat_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_key", sa.String(length=120), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("context_json", sa.String(length=4000), nullable=False, server_default="{}"),
        sa.Column("history_json", sa.String(length=8000), nullable=False, server_default="[]"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ai_chat_sessions_session_key", "ai_chat_sessions", ["session_key"], unique=True)
    op.create_index("ix_ai_chat_sessions_user_id", "ai_chat_sessions", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_ai_chat_sessions_user_id", table_name="ai_chat_sessions")
    op.drop_index("ix_ai_chat_sessions_session_key", table_name="ai_chat_sessions")
    op.drop_table("ai_chat_sessions")

    op.drop_index("ix_hostels_city", table_name="hostels")
    op.drop_column("hostels", "transport_cost")
    op.drop_column("hostels", "safety_features")
    op.drop_column("hostels", "safety_score")
    op.drop_column("hostels", "distance_km")
    op.drop_column("hostels", "campus_landmark")
    op.drop_column("hostels", "city")

    op.drop_column("mess_plans", "is_active")
    op.drop_column("mess_plans", "rating")
    op.drop_column("mess_plans", "distance_km")
    op.drop_column("mess_plans", "meal_options")
    op.drop_column("mess_plans", "monthly_cost")
    op.drop_column("mess_plans", "diet_type")
    op.drop_column("mess_plans", "city")
    op.drop_column("mess_plans", "location")
    op.drop_column("mess_plans", "area")

    op.drop_column("roommate_profiles", "bio")
    op.drop_column("roommate_profiles", "preferred_location")
    op.drop_column("roommate_profiles", "lifestyle")
    op.drop_column("roommate_profiles", "cleanliness")
