"""门诊导诊/签到单。"""
from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op
revision: str = "0162"
down_revision: Union[str, None] = "0161"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None
def upgrade() -> None:
    op.create_table("checkin_slips",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("encounters.id"), nullable=False, unique=True),
        sa.Column("code", sa.String(30), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("print_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table("checkin_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slip_id", sa.Integer(), sa.ForeignKey("checkin_slips.id"), nullable=False),
        sa.Column("department", sa.String(30), nullable=False),
        sa.Column("label", sa.String(50), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="checked_in"),
        sa.Column("queue_no", sa.String(20), nullable=False, server_default=""),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.Column("checked_by", sa.String(50), nullable=False, server_default=""),
        sa.UniqueConstraint("slip_id", "department", name="uq_checkin_slip_department"),
    )
def downgrade() -> None:
    op.drop_table("checkin_events")
    op.drop_table("checkin_slips")
