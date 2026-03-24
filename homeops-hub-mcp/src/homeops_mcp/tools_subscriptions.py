from __future__ import annotations
from typing import Any, Dict, Optional
from datetime import date, timedelta

def _title(text: str) -> Dict[str, Any]:
    return {"title": [{"type": "text", "text": {"content": text}}]}

def _select(name: str) -> Dict[str, Any]:
    return {"select": {"name": name}}

def _date(d: Optional[str]) -> Dict[str, Any]:
    return {"date": {"start": d} if d else None}

def build_subscription_properties(
    name: str,
    vendor: Optional[str] = None,
    sub_type: Optional[str] = None,
    plan: Optional[str] = None,
    billing_cycle: Optional[str] = None,
    price: Optional[float] = None,
    currency: Optional[str] = None,
    renewal_date: Optional[str] = None,
    status: str = "Active",
) -> Dict[str, Any]:
    props: Dict[str, Any] = {
        "Name": _title(name),
        "Status": _select(status),
    }
    if vendor: props["Vendor"] = {"rich_text": [{"type": "text", "text": {"content": vendor}}]}
    if sub_type: props["Type"] = _select(sub_type)
    if plan: props["Plan"] = {"rich_text": [{"type": "text", "text": {"content": plan}}]}
    if billing_cycle: props["Billing Cycle"] = _select(billing_cycle)
    if price is not None: props["Price"] = {"number": float(price)}
    if currency: props["Currency"] = _select(currency)
    if renewal_date: props["Renewal Date"] = _date(renewal_date)
    return props

def renewing_soon_filter(within_days: int) -> Dict[str, Any]:
    target = (date.today() + timedelta(days=within_days)).isoformat()
    return {
        "filter": {
            "and": [
                {"property": "Status", "select": {"equals": "Active"}},
                {"property": "Renewal Date", "date": {"is_not_empty": True}},
                {"property": "Renewal Date", "date": {"on_or_before": target}},
            ]
        }
    }

def cancel_instructions_template(vendor: Optional[str], plan: Optional[str]) -> str:
    vendor = vendor or "the vendor"
    plan = plan or "your plan"
    return "\n".join([
        "Cancellation Instructions (Draft)",
        f"- Vendor: {vendor}",
        f"- Plan: {plan}",
        "",
        "Steps:",
        "1) Open the vendor account/billing settings.",
        "2) Locate subscription management.",
        "3) Choose Cancel (or Downgrade) and confirm.",
        "",
        "Notes:",
        "- Take screenshots of the confirmation page.",
        "- Verify whether you keep access until the end of the billing period.",
        "- If you used Apple/Google in-app purchase, cancel via App Store / Google Play subscriptions.",
    ])