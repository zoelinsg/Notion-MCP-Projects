from __future__ import annotations
from typing import Any, Dict, Optional
from datetime import date, datetime, timedelta, timezone

def _title(text: str) -> Dict[str, Any]:
    return {"title": [{"type": "text", "text": {"content": text}}]}

def _rich(text: str) -> Dict[str, Any]:
    return {"rich_text": [{"type": "text", "text": {"content": text}}]}

def _select(name: str) -> Dict[str, Any]:
    return {"select": {"name": name}}

def _date(d: Optional[str]) -> Dict[str, Any]:
    # d: "YYYY-MM-DD"
    return {"date": {"start": d} if d else None}

def build_asset_properties(
    name: str,
    category: Optional[str] = None,
    brand: Optional[str] = None,
    model: Optional[str] = None,
    serial_number: Optional[str] = None,
    purchase_date: Optional[str] = None,
    warranty_end: Optional[str] = None,
    maintenance_interval_days: Optional[int] = None,
    last_maintenance: Optional[str] = None,
    manual_url: Optional[str] = None,
) -> Dict[str, Any]:
    props: Dict[str, Any] = {
        "Name": _title(name),
    }
    if category: props["Category"] = _select(category)
    if brand: props["Brand"] = {"rich_text": [{"type": "text", "text": {"content": brand}}]}
    if model: props["Model"] = {"rich_text": [{"type": "text", "text": {"content": model}}]}
    if serial_number: props["Serial Number"] = {"rich_text": [{"type": "text", "text": {"content": serial_number}}]}
    if purchase_date: props["Purchase Date"] = _date(purchase_date)
    if warranty_end: props["Warranty End"] = _date(warranty_end)
    if maintenance_interval_days is not None: props["Maintenance Interval (days)"] = {"number": maintenance_interval_days}
    if last_maintenance: props["Last Maintenance"] = _date(last_maintenance)
    if manual_url: props["Manual URL"] = {"url": manual_url}
    return props

def due_maintenance_filter(within_days: int) -> Dict[str, Any]:
    # We rely on the Date property "Next Maintenance Date" (not Formula) for robust queries.
    # Filter: Next Maintenance Date on or before today + within_days
    target = (date.today() + timedelta(days=within_days)).isoformat()
    return {
        "filter": {
            "and": [
                {"property": "Next Maintenance Date", "date": {"is_not_empty": True}},
                {"property": "Next Maintenance Date", "date": {"on_or_before": target}},
            ]
        }
    }

def action_properties(next_action: str, lifecycle_stage: str) -> Dict[str, Any]:
    return {
        "Next Action": {"select": {"name": next_action}},
        "Lifecycle Stage": {"select": {"name": lifecycle_stage}},
    }

def set_next_maintenance_date(next_date: Optional[str]) -> Dict[str, Any]:
    return {
        "Next Maintenance Date": {"date": {"start": next_date} if next_date else None}
    }

def generate_basic_maintenance_notes(category: Optional[str], brand: Optional[str], model: Optional[str]) -> str:
    # English output as requested
    lines = [
        "Maintenance Guide (Quick)",
        f"- Category: {category or 'N/A'}",
        f"- Brand/Model: {(brand or 'N/A')} {(model or '')}".strip(),
        "",
        "Routine checklist:",
        "- Inspect cables / power source",
        "- Clean vents / filters (if applicable)",
        "- Check for unusual noise/heat",
        "- Log date and observations",
        "",
        "If issues persist:",
        "- Verify warranty status",
        "- Search official manual by model number",
        "- Consider professional service for electrical/appliance repairs",
    ]
    return "\n".join(lines)