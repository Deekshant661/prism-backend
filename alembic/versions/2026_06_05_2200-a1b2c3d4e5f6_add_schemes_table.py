"""add schemes table and scheme_id to nav_history

Revision ID: a1b2c3d4e5f6
Revises: 717032b0d8a6
Create Date: 2026-06-05 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '717032b0d8a6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create schemes table
    op.create_table(
        'schemes',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('fund_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('funds.id', ondelete='CASCADE'), nullable=False),
        sa.Column('scheme_code', sa.String(20), nullable=False, unique=True),
        sa.Column('plan_type', sa.String(10), nullable=False),
        sa.Column('option_type', sa.String(10), nullable=False),
        sa.Column('expense_ratio', sa.Float(), nullable=True),
        sa.Column('is_primary', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # Indexes on schemes
    op.create_index('idx_schemes_fund_id', 'schemes', ['fund_id'])
    op.create_index('idx_schemes_scheme_code', 'schemes', ['scheme_code'])
    op.create_unique_constraint('uq_scheme_fund_plan_option', 'schemes', ['fund_id', 'plan_type', 'option_type'])

    # 2. Add scheme_id to nav_history (nullable during transition)
    op.add_column('nav_history', sa.Column('scheme_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'fk_nav_history_scheme_id',
        'nav_history', 'schemes',
        ['scheme_id'], ['id'],
        ondelete='SET NULL',
    )
    op.create_index('idx_nav_history_scheme_id', 'nav_history', ['scheme_id'])

    # 3. Add unique constraint for scheme_id + nav_date
    # Note: this allows NULLs in scheme_id (PostgreSQL treats NULLs as distinct in unique constraints)
    op.create_unique_constraint('uq_nav_scheme_date', 'nav_history', ['scheme_id', 'nav_date'])


def downgrade() -> None:
    # Remove nav_history changes
    op.drop_constraint('uq_nav_scheme_date', 'nav_history', type_='unique')
    op.drop_index('idx_nav_history_scheme_id', table_name='nav_history')
    op.drop_constraint('fk_nav_history_scheme_id', 'nav_history', type_='foreignkey')
    op.drop_column('nav_history', 'scheme_id')

    # Drop schemes table
    op.drop_constraint('uq_scheme_fund_plan_option', 'schemes', type_='unique')
    op.drop_index('idx_schemes_scheme_code', table_name='schemes')
    op.drop_index('idx_schemes_fund_id', table_name='schemes')
    op.drop_table('schemes')
