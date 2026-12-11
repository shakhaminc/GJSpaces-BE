import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict

from app.schemas.submission import SubmissionUserSummary


class ConfigBadge(BaseModel):
    id: int
    name: str

    model_config = ConfigDict(from_attributes=True)


class DomainRecordBaseResponse(BaseModel):
    id: uuid.UUID
    submission_id: uuid.UUID
    form_id: uuid.UUID
    submitted_by: SubmissionUserSummary
    assigned_to: Optional[SubmissionUserSummary] = None
    extra_fields: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime


class LeadResponse(DomainRecordBaseResponse):
    raw_lead_id: Optional[uuid.UUID] = None
    lead_source: Optional[ConfigBadge] = None
    lead_category: Optional[ConfigBadge] = None
    lead_status: Optional[ConfigBadge] = None
    customer_name: str
    lead_source_text: Optional[str] = None
    customer_contact_no: str
    normalized_contact: str
    configuration: Optional[str] = None
    preferred_location: Optional[str] = None
    tentative_budget: Optional[str] = None
    funding_ready: Optional[str] = None
    carpet_area: Optional[str] = None
    residence_type: Optional[str] = None
    current_stay_duration: Optional[str] = None
    possession_timeline: Optional[str] = None
    purchasing_purpose: Optional[str] = None
    occupation: Optional[str] = None
    company_name: Optional[str] = None
    company_location: Optional[str] = None
    designation: Optional[str] = None
    married: Optional[str] = None
    kids: Optional[str] = None
    school_details: Optional[str] = None
    want_loan: Optional[bool] = None
    tentative_loan_amount: Optional[str] = None
    preferred_bank_name: Optional[str] = None
    family_income: Optional[str] = None
    car_company: Optional[str] = None
    next_call_date: Optional[date] = None
    comment: Optional[str] = None


class ProjectResponse(DomainRecordBaseResponse):
    fos_name: Optional[str] = None
    project_name: str
    builder_name: Optional[str] = None
    rera_number: Optional[str] = None
    preferred_location: Optional[str] = None
    sub_location: Optional[str] = None
    total_land_parcel: Optional[str] = None
    total_wings: Optional[int] = None
    total_wings_launched: Optional[int] = None
    total_stories: Optional[int] = None
    flats_per_floor: Optional[int] = None
    total_units: Optional[int] = None
    carpet_area_2bhk: Optional[str] = None
    carpet_area_3bhk: Optional[str] = None
    carpet_area_4bhk: Optional[str] = None
    carpet_area_other: Optional[str] = None
    costing_2bhk: Optional[str] = None
    costing_3bhk: Optional[str] = None
    costing_4bhk: Optional[str] = None
    costing_other: Optional[str] = None
    amenities: Optional[str] = None
    unique_selling_points: Optional[str] = None
    other_builder_projects: Optional[str] = None
    rera_possession_commitment: Optional[str] = None
    project_marketed_by: Optional[str] = None
    sourcing_manager_contact: Optional[str] = None
    site_head_contact: Optional[str] = None
    cp_payout_percent: Optional[str] = None
    tagging_period: Optional[str] = None


class PlottingResponse(DomainRecordBaseResponse):
    fos_name: Optional[str] = None
    plotting_type: Optional[str] = None
    preferred_location: Optional[str] = None
    total_plots: Optional[int] = None
    min_plot_size: Optional[str] = None
    max_plot_size: Optional[str] = None
    min_costing: Optional[str] = None
    max_costing: Optional[str] = None
    fsi_per_plot: Optional[str] = None
    possession: Optional[str] = None
    other_builder_projects: Optional[str] = None
    investor_deal_available: Optional[str] = None


class CommercialProjectResponse(DomainRecordBaseResponse):
    fos_name: Optional[str] = None
    project_name: Optional[str] = None
    builder_name: Optional[str] = None
    commercial_type: Optional[str] = None
    preferred_location: Optional[str] = None
    location_landmark: Optional[str] = None
    min_carpet_office: Optional[str] = None
    max_carpet_office: Optional[str] = None
    min_carpet_shop: Optional[str] = None
    max_carpet_shop: Optional[str] = None
    min_carpet_studio: Optional[str] = None
    max_carpet_studio: Optional[str] = None
    min_cost_office: Optional[str] = None
    max_cost_office: Optional[str] = None
    min_cost_shop: Optional[str] = None
    max_cost_shop: Optional[str] = None
    min_cost_studio: Optional[str] = None
    max_cost_studio: Optional[str] = None
    possession: Optional[str] = None
    tentative_roi: Optional[str] = None
    investor_deal_available: Optional[str] = None


class LoanResponse(DomainRecordBaseResponse):
    raw_lead_id: Optional[uuid.UUID] = None
    lead_source: Optional[str] = None
    executive_name: Optional[str] = None
    customer_name: str
    customer_contact_no: str
    normalized_contact: str
    employment_status: Optional[str] = None
    loan_type: Optional[str] = None
    tentative_loan_amount: Optional[str] = None
    next_call_date: Optional[date] = None
    comment: Optional[str] = None


class PaginatedDomainListResponse(BaseModel):
    items: List[Any]
    total: int
    page: int
    limit: int
    total_pages: int


class DynamicRecordsListResponse(BaseModel):
    form_type: str
    table_name: str
    items: List[Dict[str, Any]]
    total: int
    page: int
    limit: int
    total_pages: int
