"""Add encrypted fields for sensitive data

Revision ID: 002
Revises: 001
Create Date: 2024-09-22 10:55:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import TEXT

# revision identifiers, used by Alembic.
revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add encrypted fields to tables for sensitive data storage"""

    # Add encrypted fields to users table
    op.add_column('users', sa.Column('payment_data', TEXT, nullable=True,
                                     comment='Encrypted payment data'))
    op.add_column('users', sa.Column('api_tokens', TEXT, nullable=True,
                                     comment='Encrypted API tokens'))
    op.add_column('users', sa.Column('personal_info', TEXT, nullable=True,
                                     comment='Encrypted personal information'))

    # Add encrypted fields to payments table
    op.add_column('payments', sa.Column('card_number', TEXT, nullable=True,
                                        comment='Encrypted card number'))
    op.add_column('payments', sa.Column('card_holder', TEXT, nullable=True,
                                        comment='Encrypted card holder name'))
    op.add_column('payments', sa.Column('billing_address', TEXT, nullable=True,
                                        comment='Encrypted billing address'))

    # Add encrypted field to promocodes table
    op.add_column('promocodes', sa.Column('internal_notes', TEXT, nullable=True,
                                          comment='Encrypted internal notes'))

    # Add encrypted field to ar_invite_links table
    op.add_column('ar_invite_links', sa.Column('recipient_data', TEXT, nullable=True,
                                               comment='Encrypted recipient data'))

    # Create index for encrypted fields lookup
    op.create_index('idx_users_encrypted_data', 'users',
                    ['payment_data', 'api_tokens'],
                    postgresql_where=sa.text('payment_data IS NOT NULL OR api_tokens IS NOT NULL'))

    # Create table for encryption keys history (for key rotation)
    op.create_table(
        'encryption_keys',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('key_hash', sa.String(128), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('rotated_at', sa.DateTime(), nullable=True),
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('rotation_reason', sa.String(255), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )

    # Create table for audit log of encrypted data access
    op.create_table(
        'encryption_audit',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('action', sa.String(50), nullable=False),  # encrypt, decrypt, rotate
        sa.Column('field_name', sa.String(100), nullable=False),
        sa.Column('table_name', sa.String(100), nullable=False),
        sa.Column('timestamp', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('success', sa.Boolean(), default=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )

    # Create indexes for audit table
    op.create_index('idx_encryption_audit_timestamp', 'encryption_audit', ['timestamp'])
    op.create_index('idx_encryption_audit_user_action', 'encryption_audit', ['user_id', 'action'])

    # Add column for storing password hashes securely
    op.add_column('users', sa.Column('password_hash', sa.String(255), nullable=True,
                                     comment='Hashed password for additional security'))

    # Add column for two-factor authentication
    op.add_column('users', sa.Column('totp_secret', TEXT, nullable=True,
                                     comment='Encrypted TOTP secret for 2FA'))
    op.add_column('users', sa.Column('two_factor_enabled', sa.Boolean(), default=False,
                                     comment='Is 2FA enabled for this user'))

    # Add security-related timestamps
    op.add_column('users', sa.Column('last_password_change', sa.DateTime(), nullable=True))
    op.add_column('users', sa.Column('last_security_audit', sa.DateTime(), nullable=True))

    print("✅ Encrypted fields migration completed successfully")


def downgrade() -> None:
    """Remove encrypted fields from tables"""

    # Drop encryption audit table
    op.drop_index('idx_encryption_audit_user_action', table_name='encryption_audit')
    op.drop_index('idx_encryption_audit_timestamp', table_name='encryption_audit')
    op.drop_table('encryption_audit')

    # Drop encryption keys table
    op.drop_table('encryption_keys')

    # Drop index for encrypted fields
    op.drop_index('idx_users_encrypted_data', table_name='users')

    # Remove encrypted columns from users table
    op.drop_column('users', 'last_security_audit')
    op.drop_column('users', 'last_password_change')
    op.drop_column('users', 'two_factor_enabled')
    op.drop_column('users', 'totp_secret')
    op.drop_column('users', 'password_hash')
    op.drop_column('users', 'personal_info')
    op.drop_column('users', 'api_tokens')
    op.drop_column('users', 'payment_data')

    # Remove encrypted columns from payments table
    op.drop_column('payments', 'billing_address')
    op.drop_column('payments', 'card_holder')
    op.drop_column('payments', 'card_number')

    # Remove encrypted column from promocodes table
    op.drop_column('promocodes', 'internal_notes')

    # Remove encrypted column from ar_invite_links table
    op.drop_column('ar_invite_links', 'recipient_data')

    print("✅ Encrypted fields rollback completed")