"""Python classes for the Phase 0 tables.

The tables themselves are created by database/iorta_schema.sql; these
classes only describe the columns this code uses.
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Company(Base):
    __tablename__ = "org_company"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150))


class Branch(Base):
    __tablename__ = "org_branch"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("org_company.id"))
    code: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(100))
    is_head_office: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Setting(Base):
    __tablename__ = "org_setting"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("org_branch.id"), nullable=True)
    setting_key: Mapped[str] = mapped_column(String(80))
    value_type: Mapped[str] = mapped_column(String(10), default="text")
    value: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)


class Employee(Base):
    __tablename__ = "hr_employee"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_no: Mapped[str] = mapped_column(String(20))
    last_name: Mapped[str] = mapped_column(String(60))
    first_name: Mapped[str] = mapped_column(String(60))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class User(Base):
    __tablename__ = "sec_user"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50))
    password_hash: Mapped[str] = mapped_column(String(255))
    pin_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("hr_employee.id"), nullable=True)
    display_name: Mapped[str] = mapped_column(String(100))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_pw: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Role(Base):
    __tablename__ = "sec_role"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(80))


class UserRole(Base):
    __tablename__ = "sec_user_role"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("sec_user.id"))
    role_id: Mapped[int] = mapped_column(ForeignKey("sec_role.id"))
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("org_branch.id"), nullable=True)


class RolePermission(Base):
    __tablename__ = "sec_role_permission"
    role_id: Mapped[int] = mapped_column(ForeignKey("sec_role.id"), primary_key=True)
    permission_code: Mapped[str] = mapped_column(String(60), primary_key=True)


class Terminal(Base):
    __tablename__ = "pos_terminal"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("org_branch.id"))
    name: Mapped[str] = mapped_column(String(40))
    terminal_type: Mapped[str] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Punch(Base):
    __tablename__ = "att_punch"
    id: Mapped[object] = mapped_column(Uuid, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("hr_employee.id"))
    branch_id: Mapped[int] = mapped_column(ForeignKey("org_branch.id"))
    device_id: Mapped[int] = mapped_column(Integer)
    punch_at: Mapped[datetime] = mapped_column(DateTime)
    punch_type: Mapped[str] = mapped_column(String(10))
    method: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20))


class LoginSession(Base):
    __tablename__ = "sec_login_session"
    id: Mapped[object] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("sec_user.id"))
    terminal_id: Mapped[int] = mapped_column(ForeignKey("pos_terminal.id"))
    branch_id: Mapped[int] = mapped_column(ForeignKey("org_branch.id"))
    punch_id: Mapped[object | None] = mapped_column(Uuid, nullable=True)
    login_method: Mapped[str] = mapped_column(String(12))
    started_at: Mapped[datetime] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    end_reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
