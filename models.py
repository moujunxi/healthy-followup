from sqlalchemy import Column, BigInteger, String, Float, SmallInteger, Integer, Date, JSON, TIMESTAMP, ForeignKey, text
from sqlalchemy.orm import relationship
from database import Base


class Resident(Base):
    __tablename__ = "residents"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    archive_no = Column(String(32), unique=True, nullable=False)
    name = Column(String(50), nullable=False)
    id_card = Column(String(18), unique=True, nullable=False)
    phone = Column(String(11), nullable=True)
    height = Column(Float, nullable=True)
    weight = Column(Float, nullable=True)
    hypertension = Column(Integer, nullable=False, default=0)
    diabetes = Column(Integer, nullable=False, default=0)
    coronary_heart_disease = Column(Integer, nullable=False, default=0)
    stroke = Column(Integer, nullable=False, default=0)
    copd = Column(Integer, nullable=False, default=0)
    chronic_kidney_disease = Column(Integer, nullable=False, default=0)
    openid_miniapp = Column(String(64), nullable=False)
    primary_openid = Column(String(64), nullable=True)
    relation = Column(String(20), nullable=True)
    openid_mp = Column(String(64), nullable=True)
    qrcode_url = Column(String(512), nullable=True)
    notes = Column(String(500), nullable=True)
    created_at = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))

    follow_ups = relationship("FollowUp", back_populates="resident")


class Gift(Base):
    __tablename__ = "gifts"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    status = Column(Integer, nullable=False, default=1)
    created_at = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))

    follow_ups = relationship("FollowUp", back_populates="gift")


class Staff(Base):
    __tablename__ = "staff"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="staff")
    status = Column(Integer, nullable=False, default=1)
    created_at = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))


class FollowUpField(Base):
    __tablename__ = "followup_fields"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    field_key = Column(String(32), unique=True, nullable=False)
    field_name = Column(String(100), nullable=False)
    field_type = Column(String(16), nullable=False, default="number")
    unit = Column(String(16), nullable=False, default="")
    options = Column(JSON, nullable=True)
    is_required = Column(Integer, nullable=False, default=0)
    sort_order = Column(Integer, nullable=False, default=0)
    is_active = Column(Integer, nullable=False, default=1)
    created_at = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))


class FollowUp(Base):
    __tablename__ = "follow_ups"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    resident_id = Column(BigInteger, ForeignKey("residents.id"), nullable=False)
    follow_up_date = Column(Date, nullable=False)
    quarter = Column(SmallInteger, nullable=False)
    year = Column(SmallInteger, nullable=False)
    data = Column(JSON, nullable=True)
    gift_id = Column(BigInteger, ForeignKey("gifts.id"), nullable=True)
    gift_issued = Column(Integer, nullable=False, default=0)
    created_by = Column(BigInteger, ForeignKey("staff.id"), nullable=True)
    created_at = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))

    resident = relationship("Resident", back_populates="follow_ups")
    gift = relationship("Gift", back_populates="follow_ups")


class OperationLog(Base):
    __tablename__ = "operation_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    staff_name = Column(String(50), nullable=False)
    action = Column(String(32), nullable=False)
    target = Column(String(200), nullable=False, default="")
    created_at = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))
