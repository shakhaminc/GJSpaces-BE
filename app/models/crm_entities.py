import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING, Any, Optional
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.form import Form, FormField, FormType
    from app.models.lead_config import LeadCategory, LeadSource, LeadStatus
    from app.models.raw_lead import RawLead
    from app.models.submission import FormSubmission
    from app.models.user import User


class DynamicTableColumn(Base, UUIDPrimaryKeyMixin):
    """Maps custom FormField definitions to PostgreSQL columns on custom_<form_type> tables."""
    __tablename__ = "dynamic_table_columns"

    form_type_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("form_types.id", ondelete="CASCADE"), nullable=False, index=True
    )
    field_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("form_fields.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    table_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    column_name: Mapped[str] = mapped_column(String(100), nullable=False)
    sql_type: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    form_type_obj: Mapped["FormType"] = relationship("FormType", lazy="selectin")
    field: Mapped["FormField"] = relationship("FormField", lazy="selectin")


class DomainRecordMixin:
    """Shared traceability, ownership, and extra custom-fields columns across core domain tables."""
    submission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("form_submissions.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    form_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forms.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    submitted_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    assigned_to: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    extra_fields: Mapped[Optional[Any]] = mapped_column(JSONB, nullable=True)


class Lead(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, DomainRecordMixin):
    """Structured CRM Leads table (synced from form_type='lead_form')."""
    __tablename__ = "leads"

    raw_lead_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("raw_leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    lead_source_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("lead_sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    lead_category_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("lead_categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    lead_status_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("lead_statuses.id", ondelete="SET NULL"), nullable=True, index=True
    )

    customer_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    lead_source_text: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    customer_contact_no: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    normalized_contact: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    configuration: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    preferred_location: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, index=True)
    tentative_budget: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    funding_ready: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    carpet_area: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    residence_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    current_stay_duration: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    possession_timeline: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    purchasing_purpose: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    occupation: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    company_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    company_location: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    designation: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    married: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    kids: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    school_details: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    want_loan: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True, index=True)
    tentative_loan_amount: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    preferred_bank_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    family_income: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    car_company: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    next_call_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    submitter: Mapped["User"] = relationship("User", foreign_keys="[Lead.submitted_by]", lazy="selectin")
    assignee: Mapped["User"] = relationship("User", foreign_keys="[Lead.assigned_to]", lazy="selectin")
    lead_source: Mapped[Optional["LeadSource"]] = relationship("LeadSource", lazy="selectin")
    lead_category: Mapped[Optional["LeadCategory"]] = relationship("LeadCategory", lazy="selectin")
    lead_status: Mapped[Optional["LeadStatus"]] = relationship("LeadStatus", lazy="selectin")
    raw_lead: Mapped[Optional["RawLead"]] = relationship("RawLead", lazy="selectin")


class Project(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, DomainRecordMixin):
    """Structured Residential Projects table (synced from form_type='project_form')."""
    __tablename__ = "projects"

    fos_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, index=True)
    project_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    builder_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    rera_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    preferred_location: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, index=True)
    sub_location: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    total_land_parcel: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    total_wings: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_wings_launched: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_stories: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    flats_per_floor: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_units: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    carpet_area_2bhk: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    carpet_area_3bhk: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    carpet_area_4bhk: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    carpet_area_other: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    costing_2bhk: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    costing_3bhk: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    costing_4bhk: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    costing_other: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    amenities: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    unique_selling_points: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    other_builder_projects: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rera_possession_commitment: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    project_marketed_by: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    sourcing_manager_contact: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    site_head_contact: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    cp_payout_percent: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    tagging_period: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)

    submitter: Mapped["User"] = relationship("User", foreign_keys="[Project.submitted_by]", lazy="selectin")
    assignee: Mapped["User"] = relationship("User", foreign_keys="[Project.assigned_to]", lazy="selectin")


class Plotting(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, DomainRecordMixin):
    """Structured Plotting Projects table (synced from form_type='plotting_form')."""
    __tablename__ = "plottings"

    fos_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, index=True)
    plotting_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    preferred_location: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, index=True)
    total_plots: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    min_plot_size: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    max_plot_size: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    min_costing: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    max_costing: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    fsi_per_plot: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    possession: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    other_builder_projects: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    investor_deal_available: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    submitter: Mapped["User"] = relationship("User", foreign_keys="[Plotting.submitted_by]", lazy="selectin")
    assignee: Mapped["User"] = relationship("User", foreign_keys="[Plotting.assigned_to]", lazy="selectin")


class CommercialProject(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, DomainRecordMixin):
    """Structured Commercial Projects table (synced from form_type='commercial_project_form')."""
    __tablename__ = "commercial_projects"

    fos_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, index=True)
    project_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    builder_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    commercial_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    preferred_location: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, index=True)
    location_landmark: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    min_carpet_office: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    max_carpet_office: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    min_carpet_shop: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    max_carpet_shop: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    min_carpet_studio: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    max_carpet_studio: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    min_cost_office: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    max_cost_office: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    min_cost_shop: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    max_cost_shop: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    min_cost_studio: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    max_cost_studio: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    possession: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    tentative_roi: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    investor_deal_available: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    submitter: Mapped["User"] = relationship("User", foreign_keys="[CommercialProject.submitted_by]", lazy="selectin")
    assignee: Mapped["User"] = relationship("User", foreign_keys="[CommercialProject.assigned_to]", lazy="selectin")


class Loan(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, DomainRecordMixin):
    """Structured Loan Leads table (synced from form_type='loan_form')."""
    __tablename__ = "loans"

    raw_lead_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("raw_leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    lead_source: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, index=True)
    executive_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    customer_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    customer_contact_no: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    normalized_contact: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    employment_status: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    loan_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    tentative_loan_amount: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    next_call_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    submitter: Mapped["User"] = relationship("User", foreign_keys="[Loan.submitted_by]", lazy="selectin")
    assignee: Mapped["User"] = relationship("User", foreign_keys="[Loan.assigned_to]", lazy="selectin")
    raw_lead: Mapped[Optional["RawLead"]] = relationship("RawLead", lazy="selectin")
