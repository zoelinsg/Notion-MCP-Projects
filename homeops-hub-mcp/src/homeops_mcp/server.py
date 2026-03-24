from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .config import get_settings
from .notion_client import NotionClient
from .tools_assets import (
    build_asset_properties,
    due_maintenance_filter,
    action_properties,
    set_next_maintenance_date,
    generate_basic_maintenance_notes,
)
from .tools_subscriptions import (
    build_subscription_properties,
    renewing_soon_filter,
    cancel_instructions_template,
)

mcp = FastMCP("homeops-hub-mcp")


@mcp.tool()
def ping() -> str:
    """Health check."""
    return "pong"


@mcp.tool()
def create_asset(
    name: str,
    category: str | None = None,
    brand: str | None = None,
    model: str | None = None,
    serial_number: str | None = None,
    purchase_date: str | None = None,   # YYYY-MM-DD
    warranty_end: str | None = None,    # YYYY-MM-DD
    maintenance_interval_days: int | None = None,
    last_maintenance: str | None = None,  # YYYY-MM-DD
    manual_url: str | None = None,
) -> dict:
    """Create an asset in the Assets database."""
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)
    try:
        props = build_asset_properties(
            name=name,
            category=category,
            brand=brand,
            model=model,
            serial_number=serial_number,
            purchase_date=purchase_date,
            warranty_end=warranty_end,
            maintenance_interval_days=maintenance_interval_days,
            last_maintenance=last_maintenance,
            manual_url=manual_url,
        )
        page = notion.create_page(s.assets_db_id, props)
        return {"ok": True, "page_id": page["id"], "url": page.get("url")}
    finally:
        notion.close()


@mcp.tool()
def list_assets_due_maintenance(within_days: int = 14) -> dict:
    """List assets whose Next Maintenance Date is within N days."""
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)
    try:
        payload = due_maintenance_filter(within_days)
        res = notion.query_database(s.assets_db_id, payload)
        items = []
        for r in res.get("results", []):
            props = r.get("properties", {})
            name = props.get("Name", {}).get("title", [])
            title = name[0]["plain_text"] if name else "(untitled)"
            items.append({"page_id": r["id"], "name": title, "url": r.get("url")})
        return {"ok": True, "count": len(items), "items": items}
    finally:
        notion.close()


@mcp.tool()
def mark_asset_needs_attention(
    page_id: str,
    next_action: str = "Maintain",
    lifecycle_stage: str = "Maintenance",
) -> dict:
    """Update an asset to Needs Attention state."""
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)
    try:
        props = action_properties(next_action=next_action, lifecycle_stage=lifecycle_stage)
        notion.update_page(page_id, props)
        return {"ok": True, "page_id": page_id}
    finally:
        notion.close()


@mcp.tool()
def write_asset_maintenance_notes(
    page_id: str,
    category: str | None = None,
    brand: str | None = None,
    model: str | None = None,
) -> dict:
    """Write a simple English maintenance guide into Manual Notes."""
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)
    try:
        notes = generate_basic_maintenance_notes(category, brand, model)
        props = {"Manual Notes": {"rich_text": [{"type": "text", "text": {"content": notes}}]}}
        notion.update_page(page_id, props)
        return {"ok": True, "page_id": page_id}
    finally:
        notion.close()


@mcp.tool()
def create_subscription(
    name: str,
    vendor: str | None = None,
    sub_type: str | None = None,
    plan: str | None = None,
    billing_cycle: str | None = None,
    price: float | None = None,
    currency: str | None = None,
    renewal_date: str | None = None,  # YYYY-MM-DD
    status: str = "Active",
) -> dict:
    """Create a subscription in the Subscriptions database."""
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)
    try:
        props = build_subscription_properties(
            name=name,
            vendor=vendor,
            sub_type=sub_type,
            plan=plan,
            billing_cycle=billing_cycle,
            price=price,
            currency=currency,
            renewal_date=renewal_date,
            status=status,
        )
        page = notion.create_page(s.subscriptions_db_id, props)
        return {"ok": True, "page_id": page["id"], "url": page.get("url")}
    finally:
        notion.close()


@mcp.tool()
def list_subscriptions_renewing(within_days: int = 14) -> dict:
    """List active subscriptions renewing within N days."""
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)
    try:
        payload = renewing_soon_filter(within_days)
        res = notion.query_database(s.subscriptions_db_id, payload)
        items = []
        for r in res.get("results", []):
            props = r.get("properties", {})
            name = props.get("Name", {}).get("title", [])
            title = name[0]["plain_text"] if name else "(untitled)"
            items.append({"page_id": r["id"], "name": title, "url": r.get("url")})
        return {"ok": True, "count": len(items), "items": items}
    finally:
        notion.close()


@mcp.tool()
def write_cancel_instructions(
    page_id: str,
    vendor: str | None = None,
    plan: str | None = None,
) -> dict:
    """Write a cancellation instruction draft into Cancel Instructions."""
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)
    try:
        text = cancel_instructions_template(vendor, plan)
        props = {"Cancel Instructions": {"rich_text": [{"type": "text", "text": {"content": text}}]}}
        notion.update_page(page_id, props)
        return {"ok": True, "page_id": page_id}
    finally:
        notion.close()


@mcp.tool()
def sync_next_maintenance_dates(page_size: int = 50) -> dict:
    """
    Sync 'Next Maintenance Date' (Date property) from 'Next Maintenance' (Formula date).
    This makes Calendar view reliable.
    """
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)

    updated = 0
    skipped = 0
    errors = 0

    try:
        cursor = None
        while True:
            payload = {"page_size": page_size}
            if cursor:
                payload["start_cursor"] = cursor

            res = notion.query_database(s.assets_db_id, payload)
            results = res.get("results", [])

            for r in results:
                props = r.get("properties", {})
                page_id = r["id"]

                # ---- FIX: Formula property structure ----
                nm = props.get("Next Maintenance", {})
                nm_date = None
                if nm.get("type") == "formula":
                    f = nm.get("formula", {})
                    if f.get("type") == "date" and f.get("date"):
                        nm_date = f["date"].get("start")

                # Current Date property
                nmd = props.get("Next Maintenance Date", {})
                current = None
                if nmd.get("date"):
                    current = nmd["date"].get("start")

                if not nm_date:
                    skipped += 1
                    continue

                if current == nm_date:
                    skipped += 1
                    continue

                try:
                    notion.update_page(page_id, {"Next Maintenance Date": {"date": {"start": nm_date}}})
                    updated += 1
                except Exception:
                    errors += 1

            if not res.get("has_more"):
                break
            cursor = res.get("next_cursor")

        return {"ok": True, "updated": updated, "skipped": skipped, "errors": errors}
    finally:
        notion.close()

@mcp.tool()
def run_maintenance_reminder(within_days: int = 14, write_notes: bool = True) -> dict:
    """
    Mark assets due for maintenance within N days:
    - Next Action = Maintain
    - Lifecycle Stage = Maintenance
    Optionally write a basic maintenance note into Manual Notes.
    """
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)

    try:
        payload = due_maintenance_filter(within_days)
        res = notion.query_database(s.assets_db_id, payload)

        updated = 0
        noted = 0
        items = []

        for r in res.get("results", []):
            page_id = r["id"]
            props = r.get("properties", {})

            # update action + stage
            notion.update_page(page_id, action_properties("Maintain", "Maintenance"))
            updated += 1

            # optionally write notes
            if write_notes:
                # fetch minimal fields for better notes (if exist)
                category = props.get("Category", {}).get("select", {}).get("name")
                brand_rich = props.get("Brand", {}).get("rich_text", [])
                brand = brand_rich[0]["plain_text"] if brand_rich else None
                model_rich = props.get("Model", {}).get("rich_text", [])
                model = model_rich[0]["plain_text"] if model_rich else None

                notes = generate_basic_maintenance_notes(category, brand, model)
                notion.update_page(page_id, {"Manual Notes": {"rich_text": [{"type": "text", "text": {"content": notes}}]}})
                noted += 1

            # return list for demo
            name_title = props.get("Name", {}).get("title", [])
            title = name_title[0]["plain_text"] if name_title else "(untitled)"
            items.append({"page_id": page_id, "name": title, "url": r.get("url")})

        return {"ok": True, "count": len(items), "updated": updated, "notes_written": noted, "items": items}
    finally:
        notion.close()

@mcp.tool()
def run_subscription_reminder(within_days: int = 14, write_cancel_instructions: bool = True) -> dict:
    """
    For subscriptions renewing within N days (and Active):
    - Optionally write cancel instructions
    - Set Next Action = Review (if the property exists)
    """
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)
    try:
        payload = renewing_soon_filter(within_days)
        res = notion.query_database(s.subscriptions_db_id, payload)

        updated = 0
        noted = 0
        items = []

        for r in res.get("results", []):
            page_id = r["id"]
            props = r.get("properties", {})

            # Update Next Action if you have this property in Subscriptions DB
            # (Safe: only update when property exists)
            if "Next Action" in props:
                notion.update_page(page_id, {"Next Action": {"select": {"name": "Review"}}})
                updated += 1

            if write_cancel_instructions:
                vendor_rich = props.get("Vendor", {}).get("rich_text", [])
                vendor = vendor_rich[0]["plain_text"] if vendor_rich else None

                plan_rich = props.get("Plan", {}).get("rich_text", [])
                plan = plan_rich[0]["plain_text"] if plan_rich else None

                text = cancel_instructions_template(vendor, plan)
                notion.update_page(page_id, {"Cancel Instructions": {"rich_text": [{"type": "text", "text": {"content": text}}]}})
                noted += 1

            name_title = props.get("Name", {}).get("title", [])
            title = name_title[0]["plain_text"] if name_title else "(untitled)"
            items.append({"page_id": page_id, "name": title, "url": r.get("url")})

        return {"ok": True, "count": len(items), "updated": updated, "cancel_notes_written": noted, "items": items}
    finally:
        notion.close()

@mcp.tool()
def run_subscription_reminder(within_days: int = 14, write_cancel_instructions: bool = True) -> dict:
    """
    For subscriptions renewing within N days (and Active):
    - Optionally write cancel instructions into 'Cancel Instructions'
    - Set 'Next Action' = 'Review' (if property exists)
    """
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)
    try:
        payload = renewing_soon_filter(within_days)
        res = notion.query_database(s.subscriptions_db_id, payload)

        updated = 0
        noted = 0
        items = []

        for r in res.get("results", []):
            page_id = r["id"]
            props = r.get("properties", {})

            # Mark Next Action
            if "Next Action" in props:
                notion.update_page(page_id, {"Next Action": {"select": {"name": "Review"}}})
                updated += 1

            # Write cancel instructions
            if write_cancel_instructions:
                vendor_rich = props.get("Vendor", {}).get("rich_text", [])
                vendor = vendor_rich[0]["plain_text"] if vendor_rich else None

                plan_rich = props.get("Plan", {}).get("rich_text", [])
                plan = plan_rich[0]["plain_text"] if plan_rich else None

                text = cancel_instructions_template(vendor, plan)
                notion.update_page(
                    page_id,
                    {"Cancel Instructions": {"rich_text": [{"type": "text", "text": {"content": text}}]}},
                )
                noted += 1

            name_title = props.get("Name", {}).get("title", [])
            title = name_title[0]["plain_text"] if name_title else "(untitled)"
            items.append({"page_id": page_id, "name": title, "url": r.get("url")})

        return {"ok": True, "count": len(items), "updated": updated, "cancel_notes_written": noted, "items": items}
    finally:
        notion.close()

@mcp.tool()
def daily_run(within_days: int = 14) -> dict:
    """
    One-click daily ops:
    1) Sync asset maintenance dates for Calendar
    2) Mark assets due for maintenance
    3) Mark subscriptions renewing soon + write cancel instructions
    """
    sync_res = sync_next_maintenance_dates()
    maint_res = run_maintenance_reminder(within_days, True)
    sub_res = run_subscription_reminder(within_days, True)
    return {"ok": True, "sync": sync_res, "maintenance": maint_res, "subscriptions": sub_res}

def main() -> None:
    # stdio transport (best default for Claude Desktop / Cursor / VS Code MCP configs)
    mcp.run()


if __name__ == "__main__":
    main()