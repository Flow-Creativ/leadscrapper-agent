"""CSV export for leads."""

import csv
from datetime import datetime
from pathlib import Path

from src.models.lead import FinalLead
from src.utils.logger import get_logger

logger = get_logger("csv_export")


class CSVExporter:
    """Export leads to CSV format."""

    # Column order for CSV output
    COLUMNS = [
        "name",
        "phone",
        "email",
        "whatsapp",
        "website",
        "address",
        "category",
        "rating",
        "review_count",
        "score",
        "tier",
        "owner_name",
        "linkedin",
        "facebook",
        "instagram",
        "maps_url",
        "email_subject",
        "email_body",
        "linkedin_message",
        "whatsapp_message",
        "cold_call_script",
    ]

    def __init__(self, output_dir: Path | str):
        """Initialize the exporter.

        Args:
            output_dir: Directory to write CSV files.
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def export(
        self,
        leads: list[FinalLead],
        filename: str | None = None,
    ) -> Path:
        """Export leads to CSV file.

        Args:
            leads: List of FinalLead objects.
            filename: Output filename. Defaults to timestamped name.

        Returns:
            Path to the created CSV file.
        """
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"leads_{timestamp}.csv"

        filepath = self.output_dir / filename

        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=self.COLUMNS, extrasaction="ignore")
            writer.writeheader()

            for lead in leads:
                row = lead.to_flat_dict()
                writer.writerow(row)

        logger.info("csv_exported", filepath=str(filepath), count=len(leads))
        return filepath

    def export_simple(
        self,
        leads: list[FinalLead],
        filename: str | None = None,
    ) -> Path:
        """Export leads to a simplified CSV (without outreach messages).

        Args:
            leads: List of FinalLead objects.
            filename: Output filename.

        Returns:
            Path to the created CSV file.
        """
        simple_columns = [
            "name",
            "phone",
            "email",
            "whatsapp",
            "website",
            "address",
            "category",
            "rating",
            "review_count",
            "score",
            "tier",
            "owner_name",
            "linkedin",
            "maps_url",
        ]

        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"leads_simple_{timestamp}.csv"

        filepath = self.output_dir / filename

        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=simple_columns, extrasaction="ignore")
            writer.writeheader()

            for lead in leads:
                row = lead.to_flat_dict()
                writer.writerow(row)

        logger.info("csv_simple_exported", filepath=str(filepath), count=len(leads))
        return filepath
