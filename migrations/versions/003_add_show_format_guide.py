"""Add show_format_guide field to users table

Revision ID: 003
Revises: 002
Create Date: 2026-01-20 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '003'
down_revision = '002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add show_format_guide column to users table"""

    # Add show_format_guide column with default True
    op.add_column('users', sa.Column('show_format_guide', sa.Boolean(),
                                     nullable=True,
                                     server_default=sa.text('true'),
                                     comment='Show file format guide before upload'))

    print("✅ show_format_guide column added to users table")


def downgrade() -> None:
    """Remove show_format_guide column from users table"""

    op.drop_column('users', 'show_format_guide')

    print("✅ show_format_guide column removed from users table")
