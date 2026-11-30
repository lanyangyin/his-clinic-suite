from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class CheckinSlip(Base):
    __tablename__ = "checkin_slips"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    encounter_id: Mapped[int] = mapped_column(ForeignKey("encounters.id"), nullable=False, unique=True, index=True)
    code: Mapped[str] = mapped_column(String(30), nullable=False, unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    print_count: Mapped[int] = mapped_column(default=0, server_default="0", nullable=False)
    events: Mapped[list["CheckinEvent"]] = relationship(
        back_populates="slip", cascade="all, delete-orphan"
    )


class CheckinEvent(Base):
    __tablename__ = "checkin_events"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    slip_id: Mapped[int] = mapped_column(ForeignKey("checkin_slips.id"), nullable=False, index=True)
    department: Mapped[str] = mapped_column(String(30), nullable=False)
    label: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="checked_in", nullable=False)
    queue_no: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    checked_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    checked_by: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    slip: Mapped["CheckinSlip"] = relationship(back_populates="events")

    __table_args__ = (UniqueConstraint("slip_id", "department", name="uq_checkin_slip_department"),)
