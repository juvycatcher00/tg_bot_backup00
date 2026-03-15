"""Initial migration - Create all tables

Revision ID: 001
Revises:
Create Date: 2024-12-20 10:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create all initial tables"""

    # Create subscriptions table
    op.create_table('subscriptions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name_ru', sa.String(255), nullable=False),
        sa.Column('name_en', sa.String(255), nullable=False),
        sa.Column('description_ru', sa.Text()),
        sa.Column('description_en', sa.Text()),
        sa.Column('price', sa.Numeric(10, 2), nullable=False),
        sa.Column('price_ru', sa.Numeric(10, 2)),
        sa.Column('price_en', sa.Numeric(10, 2)),
        sa.Column('beats_limit', sa.Integer(), default=0),
        sa.Column('loops_limit', sa.Integer(), default=0),
        sa.Column('duration_days', sa.Integer(), default=30),
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.PrimaryKeyConstraint('id')
    )

    # Create users table
    op.create_table('users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('telegram_id', sa.BigInteger(), nullable=False),
        sa.Column('username', sa.String(255)),
        sa.Column('nickname', sa.String(255), nullable=False),
        sa.Column('lang', sa.String(10), default='ru'),
        sa.Column('subscription_id', sa.Integer(), sa.ForeignKey('subscriptions.id'), default=1),
        sa.Column('beats_left', sa.Integer(), default=0),
        sa.Column('loops_left', sa.Integer(), default=0),
        sa.Column('subscription_expiry', sa.DateTime()),
        sa.Column('notify_limits', sa.Boolean(), default=True),
        sa.Column('role', sa.String(50), default='user'),
        sa.Column('is_admin', sa.Boolean(), default=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('telegram_id')
    )

    op.create_index('idx_users_telegram_id', 'users', ['telegram_id'])
    op.create_index('idx_users_username', 'users', ['username'])
    op.create_index('idx_users_subscription_id', 'users', ['subscription_id'])
    op.create_index('idx_users_created_at', 'users', ['created_at'])

    # Create payments table
    op.create_table('payments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('subscription_id', sa.Integer(), sa.ForeignKey('subscriptions.id')),
        sa.Column('amount', sa.Numeric(10, 2), nullable=False),
        sa.Column('currency', sa.String(10), default='RUB'),
        sa.Column('status', sa.String(50), default='pending'),
        sa.Column('payment_type', sa.String(50)),
        sa.Column('payment_method', sa.String(50)),
        sa.Column('transaction_id', sa.String(255)),
        sa.Column('screenshot_file_id', sa.String(255)),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column('processed_at', sa.DateTime()),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('transaction_id')
    )

    op.create_index('idx_payments_user_id', 'payments', ['user_id'])
    op.create_index('idx_payments_status', 'payments', ['status'])
    op.create_index('idx_payments_user_status', 'payments', ['user_id', 'status'])
    op.create_index('idx_payments_created_at', 'payments', ['created_at'])

    # Create promocodes table
    op.create_table('promocodes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(50), nullable=False),
        sa.Column('discount_percent', sa.Integer(), default=0),
        sa.Column('discount_amount', sa.Numeric(10, 2), default=0),
        sa.Column('subscription_id', sa.Integer(), sa.ForeignKey('subscriptions.id')),
        sa.Column('max_uses', sa.Integer()),
        sa.Column('current_uses', sa.Integer(), default=0),
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('expires_at', sa.DateTime()),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )

    op.create_index('idx_promocodes_code', 'promocodes', ['code'])
    op.create_index('idx_promocodes_active', 'promocodes', ['is_active'])

    # Create promocode_uses table
    op.create_table('promocode_uses',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('promocode_id', sa.Integer(), sa.ForeignKey('promocodes.id'), nullable=False),
        sa.Column('used_at', sa.DateTime(), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'promocode_id', name='uq_user_promocode')
    )

    op.create_index('idx_promocode_uses_promocode', 'promocode_uses', ['promocode_id'])
    op.create_index('idx_promocode_uses_used_at', 'promocode_uses', ['used_at'])

    # Create admins table
    op.create_table('admins',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('telegram_id', sa.BigInteger(), nullable=False),
        sa.Column('username', sa.String(255)),
        sa.Column('nickname', sa.String(255)),
        sa.Column('role', sa.String(50), nullable=False),
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('telegram_id')
    )

    op.create_index('idx_admins_telegram_id', 'admins', ['telegram_id'])
    op.create_index('idx_admins_role', 'admins', ['role'])

    # Create user_files table
    op.create_table('user_files',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('file_id', sa.String(255), nullable=False),
        sa.Column('file_name', sa.String(255)),
        sa.Column('file_size', sa.Integer()),
        sa.Column('file_type', sa.String(50)),
        sa.Column('artist_producer_name', sa.String(255)),
        sa.Column('upload_date', sa.DateTime(), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id')
    )

    op.create_index('idx_files_user_id', 'user_files', ['user_id'])
    op.create_index('idx_files_type', 'user_files', ['file_type'])
    op.create_index('idx_files_upload_date', 'user_files', ['upload_date'])

    # Create user_sessions table
    op.create_table('user_sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('session_data', sa.Text()),
        sa.Column('last_activity', sa.DateTime(), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id')
    )

    op.create_index('idx_sessions_user_id', 'user_sessions', ['user_id'])
    op.create_index('idx_sessions_last_activity', 'user_sessions', ['last_activity'])
    op.create_index('idx_sessions_active', 'user_sessions', ['user_id', 'is_active'])

    # Create audit_logs table
    op.create_table('audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.BigInteger()),
        sa.Column('action', sa.String(255), nullable=False),
        sa.Column('entity_type', sa.String(100)),
        sa.Column('entity_id', sa.Integer()),
        sa.Column('old_value', sa.Text()),
        sa.Column('new_value', sa.Text()),
        sa.Column('ip_address', sa.String(45)),
        sa.Column('user_agent', sa.String(255)),
        sa.Column('result', sa.String(50)),
        sa.Column('error_message', sa.Text()),
        sa.Column('timestamp', sa.DateTime(), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id')
    )

    op.create_index('idx_audit_user_id', 'audit_logs', ['user_id'])
    op.create_index('idx_audit_action', 'audit_logs', ['action'])
    op.create_index('idx_audit_user_action', 'audit_logs', ['user_id', 'action'])
    op.create_index('idx_audit_timestamp', 'audit_logs', ['timestamp'])


def downgrade() -> None:
    """Drop all tables"""
    op.drop_table('audit_logs')
    op.drop_table('user_sessions')
    op.drop_table('user_files')
    op.drop_table('admins')
    op.drop_table('promocode_uses')
    op.drop_table('promocodes')
    op.drop_table('payments')
    op.drop_table('users')
    op.drop_table('subscriptions')