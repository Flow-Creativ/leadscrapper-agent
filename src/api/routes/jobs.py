"""Jobs management endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.middleware.supabase_auth import AuthUser, verify_supabase_token
from src.api.schemas.responses import (
    JobListResponse,
    JobProgress,
    JobStatusResponse,
    JobSummary,
    LeadResponse,
)
from src.api.services.job_manager import job_manager
from src.utils.logger import get_logger

router = APIRouter()
logger = get_logger("jobs_route")


def _get_db_service():
    """Get database service if configured."""
    try:
        from src.api.services.database import db_service
        if db_service.is_configured():
            return db_service
    except Exception:
        pass
    return None


@router.get("/jobs", response_model=JobListResponse)
async def list_jobs(
    auth_user: AuthUser = Depends(verify_supabase_token),
) -> JobListResponse:
    """List all jobs for the authenticated user."""
    # First try in-memory jobs (for active/running jobs)
    in_memory_jobs = job_manager.get_jobs_for_user(auth_user.user_id)
    in_memory_job_ids = {j.job_id for j in in_memory_jobs}

    job_responses = []

    # Add in-memory jobs first (most up-to-date for running jobs)
    for job in in_memory_jobs:
        job_responses.append(
            JobStatusResponse(
                job_id=job.job_id,
                status=job.status,
                query=job.query,
                created_at=job.created_at,
                started_at=job.started_at,
                completed_at=job.completed_at,
                progress=job.progress,
                summary=job.summary,
                error=job.error,
            )
        )

    # Then add historical jobs from database (if configured)
    db = _get_db_service()
    if db:
        try:
            db_jobs = db.get_jobs_for_user(auth_user.user_id)
            for db_job in db_jobs:
                # Skip if already in memory (in-memory is more current)
                if db_job["job_id"] in in_memory_job_ids:
                    continue

                # Parse summary if present
                summary = None
                if db_job.get("summary"):
                    summary = JobSummary(**db_job["summary"])

                # Parse progress if present
                progress = None
                if db_job.get("progress"):
                    progress = JobProgress(**db_job["progress"])

                job_responses.append(
                    JobStatusResponse(
                        job_id=db_job["job_id"],
                        status=db_job["status"],
                        query=db_job["query"],
                        created_at=db_job["created_at"],
                        started_at=db_job.get("started_at"),
                        completed_at=db_job.get("completed_at"),
                        progress=progress,
                        summary=summary,
                        error=db_job.get("error"),
                    )
                )
        except Exception:
            pass  # Fallback to in-memory only if DB fails

    # Sort by created_at descending (handle both timezone-aware and naive datetimes)
    def get_sort_key(j):
        dt = j.created_at
        if dt is None:
            return datetime.min.replace(tzinfo=timezone.utc)
        # If it's a string, parse it
        if isinstance(dt, str):
            dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
        # Make timezone-naive datetimes aware (assume UTC)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    job_responses.sort(key=get_sort_key, reverse=True)

    return JobListResponse(jobs=job_responses, total=len(job_responses))


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(
    job_id: str,
    auth_user: AuthUser = Depends(verify_supabase_token),
) -> JobStatusResponse:
    """Get status of a specific job."""
    # First try in-memory
    job = job_manager.get_job(job_id)

    if job:
        # Check ownership
        if job.user_id != auth_user.user_id and auth_user.user_id != "dev-user":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this job",
            )

        return JobStatusResponse(
            job_id=job.job_id,
            status=job.status,
            query=job.query,
            created_at=job.created_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
            progress=job.progress,
            summary=job.summary,
            error=job.error,
        )

    # Fallback to database for historical jobs
    db = _get_db_service()
    if db:
        try:
            db_job = db.get_job(job_id)
            if db_job:
                # Check ownership
                if db_job["user_id"] != auth_user.user_id and auth_user.user_id != "dev-user":
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Not authorized to access this job",
                    )

                summary = None
                if db_job.get("summary"):
                    summary = JobSummary(**db_job["summary"])

                # Parse progress if present
                progress = None
                if db_job.get("progress"):
                    progress = JobProgress(**db_job["progress"])

                return JobStatusResponse(
                    job_id=db_job["job_id"],
                    status=db_job["status"],
                    query=db_job["query"],
                    created_at=db_job["created_at"],
                    started_at=db_job.get("started_at"),
                    completed_at=db_job.get("completed_at"),
                    progress=progress,
                    summary=summary,
                    error=db_job.get("error"),
                )
        except HTTPException:
            raise
        except Exception:
            pass

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Job {job_id} not found",
    )


@router.get("/jobs/{job_id}/leads", response_model=list[LeadResponse])
async def get_job_leads(
    job_id: str,
    auth_user: AuthUser = Depends(verify_supabase_token),
) -> list[LeadResponse]:
    """Get all leads for a job."""
    # First try in-memory job
    job = job_manager.get_job(job_id)

    if job:
        # Check ownership
        if job.user_id != auth_user.user_id and auth_user.user_id != "dev-user":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this job",
            )

        leads = []
        for lead in job.leads:
            leads.append(
                LeadResponse(
                    name=lead.name,
                    phone=lead.phone,
                    email=lead.email,
                    whatsapp=lead.whatsapp,
                    website=lead.website,
                    address=lead.address,
                    category=lead.category,
                    rating=lead.rating,
                    review_count=lead.review_count,
                    score=lead.score,
                    tier=lead.tier,
                    owner_name=lead.owner_name,
                    linkedin=lead.linkedin,
                    facebook=lead.scored_lead.lead.social_links.facebook,
                    instagram=lead.scored_lead.lead.social_links.instagram,
                    maps_url=lead.scored_lead.lead.raw.maps_url,
                    outreach={
                        "email_subject": lead.outreach.email_subject,
                        "email_body": lead.outreach.email_body,
                        "linkedin_message": lead.outreach.linkedin_message,
                        "whatsapp_message": lead.outreach.whatsapp_message,
                        "cold_call_script": lead.outreach.cold_call_script,
                    },
                )
            )
        return leads

    # Fallback to database for historical jobs
    db = _get_db_service()
    if db:
        try:
            # First verify the job exists and check ownership
            db_job = db.get_job(job_id)
            if db_job:
                if db_job["user_id"] != auth_user.user_id and auth_user.user_id != "dev-user":
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Not authorized to access this job",
                    )

                # Get leads from database
                db_leads = db.get_leads_for_job(job_id)
                leads = []
                for db_lead in db_leads:
                    # Get raw_data if available (contains full lead info)
                    raw = db_lead.get("raw_data", {})
                    leads.append(
                        LeadResponse(
                            name=db_lead.get("name", ""),
                            phone=db_lead.get("phone"),
                            email=db_lead.get("email"),
                            whatsapp=db_lead.get("whatsapp"),
                            website=db_lead.get("website"),
                            address=db_lead.get("address"),
                            category=db_lead.get("category"),
                            rating=db_lead.get("rating"),
                            review_count=db_lead.get("review_count", 0),
                            score=db_lead.get("score", 0),
                            tier=db_lead.get("tier"),
                            owner_name=db_lead.get("owner_name"),
                            linkedin=db_lead.get("linkedin"),
                            facebook=db_lead.get("facebook") or raw.get("facebook"),
                            instagram=db_lead.get("instagram") or raw.get("instagram"),
                            maps_url=db_lead.get("maps_url") or raw.get("maps_url"),
                            outreach=db_lead.get("outreach") or raw.get("outreach"),
                        )
                    )
                return leads
        except HTTPException:
            raise
        except Exception as e:
            logger.error("get_job_leads_db_error", job_id=job_id, error=str(e))

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Job {job_id} not found",
    )


@router.delete("/jobs/{job_id}")
async def cancel_job(
    job_id: str,
    auth_user: AuthUser = Depends(verify_supabase_token),
) -> dict:
    """Cancel a running job."""
    job = job_manager.get_job(job_id)

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )

    # Check ownership
    if job.user_id != auth_user.user_id and auth_user.user_id != "dev-user":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to cancel this job",
        )

    if job.status not in ("pending", "running"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel job with status: {job.status}",
        )

    success = job_manager.cancel_job(job_id)

    if success:
        return {"message": f"Job {job_id} cancelled", "status": "cancelled"}
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to cancel job",
        )
