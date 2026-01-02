"""JSON export for leads."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from src.models.lead import FinalLead
from src.utils.logger import get_logger

logger = get_logger("json_export")


class JSONExporter:
    """Export leads to JSON format."""

    def __init__(self, output_dir: Path | str):
        """Initialize the exporter.

        Args:
            output_dir: Directory to write JSON files.
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def export(
        self,
        leads: list[FinalLead],
        query: str,
        filename: str | None = None,
    ) -> Path:
        """Export leads to JSON file with metadata.

        Args:
            leads: List of FinalLead objects.
            query: Original search query.
            filename: Output filename. Defaults to timestamped name.

        Returns:
            Path to the created JSON file.
        """
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"leads_{timestamp}.json"

        filepath = self.output_dir / filename

        # Build output structure
        output = {
            "metadata": {
                "query": query,
                "total_leads": len(leads),
                "generated_at": datetime.utcnow().isoformat(),
                "tiers": self._count_tiers(leads),
            },
            "leads": [self._lead_to_dict(lead) for lead in leads],
        }

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2, ensure_ascii=False, default=str)

        logger.info("json_exported", filepath=str(filepath), count=len(leads))
        return filepath

    def _lead_to_dict(self, lead: FinalLead) -> dict[str, Any]:
        """Convert FinalLead to dictionary for JSON export."""
        raw = lead.scored_lead.lead.raw
        enriched = lead.scored_lead.lead
        score = lead.scored_lead.score

        return {
            "business": {
                "place_id": raw.place_id,
                "name": raw.name,
                "phone": raw.phone,
                "website": raw.website,
                "address": raw.address,
                "category": raw.category,
                "rating": raw.rating,
                "review_count": raw.review_count,
                "maps_url": raw.maps_url,
            },
            "enrichment": {
                "emails": enriched.emails,
                "primary_email": enriched.primary_email,
                "whatsapp": enriched.whatsapp,
                "owner_name": enriched.owner_name,
                "social_links": {
                    "linkedin": enriched.social_links.linkedin,
                    "facebook": enriched.social_links.facebook,
                    "instagram": enriched.social_links.instagram,
                    "twitter": enriched.social_links.twitter,
                },
            },
            "scoring": {
                "total": round(score.total, 1),
                "tier": score.tier,
                "breakdown": {
                    "rating": score.rating_score,
                    "reviews": score.review_score,
                    "completeness": score.completeness_score,
                    "social_presence": score.social_presence_score,
                },
            },
            "outreach": {
                "email": {
                    "subject": lead.outreach.email_subject,
                    "body": lead.outreach.email_body,
                },
                "linkedin_message": lead.outreach.linkedin_message,
                "whatsapp_message": lead.outreach.whatsapp_message,
                "cold_call_script": lead.outreach.cold_call_script,
            },
            "metadata": {
                "scraped_at": raw.scraped_at.isoformat() if raw.scraped_at else None,
                "processed_at": lead.processed_at.isoformat() if lead.processed_at else None,
            },
        }

    def _count_tiers(self, leads: list[FinalLead]) -> dict[str, int]:
        """Count leads by tier."""
        tiers = {"hot": 0, "warm": 0, "cold": 0}
        for lead in leads:
            tier = lead.tier
            tiers[tier] = tiers.get(tier, 0) + 1
        return tiers

    def export_jsonl(
        self,
        leads: list[FinalLead],
        filename: str | None = None,
    ) -> Path:
        """Export leads to JSON Lines format (one JSON object per line).

        Args:
            leads: List of FinalLead objects.
            filename: Output filename.

        Returns:
            Path to the created JSONL file.
        """
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"leads_{timestamp}.jsonl"

        filepath = self.output_dir / filename

        with open(filepath, "w", encoding="utf-8") as f:
            for lead in leads:
                line = json.dumps(self._lead_to_dict(lead), ensure_ascii=False, default=str)
                f.write(line + "\n")

        logger.info("jsonl_exported", filepath=str(filepath), count=len(leads))
        return filepath
