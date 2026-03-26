from __future__ import annotations

from datetime import date, timedelta

from mcp.server.fastmcp import FastMCP

from .config import get_settings
from .notion_client import NotionClient
from .tools_assets import (
    action_properties,
    build_asset_properties,
    due_maintenance_filter,
    generate_basic_maintenance_notes,
)
from .tools_subscriptions import (
    build_subscription_properties,
    cancel_instructions_template,
    renewing_soon_filter,
)

mcp = FastMCP("homeops-hub-mcp")

# Basic / Utilities
@mcp.tool()
def ping() -> str:
    """Health check."""
    return "pong"


def _heading(text: str, level: int = 2) -> dict:
    key = "heading_2" if level == 2 else "heading_3"
    return {"type": key, key: {"rich_text": [{"type": "text", "text": {"content": text}}]}}


def _paragraph(text: str) -> dict:
    return {"type": "paragraph", "paragraph": {"rich_text": [{"type": "text", "text": {"content": text}}]}}


def _divider() -> dict:
    return {"type": "divider", "divider": {}}


def _bulleted_link(text: str, url: str) -> dict:
    return {
        "type": "bulleted_list_item",
        "bulleted_list_item": {
            "rich_text": [{"type": "text", "text": {"content": text, "link": {"url": url}}}]
        },
    }

# Assets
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
            payload: dict = {"page_size": page_size}
            if cursor:
                payload["start_cursor"] = cursor

            res = notion.query_database(s.assets_db_id, payload)
            results = res.get("results", [])

            for r in results:
                props = r.get("properties", {})
                page_id = r["id"]

                # Formula property: {"type":"formula","formula":{"type":"date","date":{"start":...}}}
                nm = props.get("Next Maintenance", {})
                nm_date = None
                if nm.get("type") == "formula":
                    f = nm.get("formula", {})
                    if f.get("type") == "date" and f.get("date"):
                        nm_date = f["date"].get("start")

                # Date property: {"date":{"start":...}}
                nmd = props.get("Next Maintenance Date", {})
                current = nmd.get("date", {}).get("start") if nmd.get("date") else None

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
                category = props.get("Category", {}).get("select", {}).get("name")
                brand_rich = props.get("Brand", {}).get("rich_text", [])
                brand = brand_rich[0]["plain_text"] if brand_rich else None
                model_rich = props.get("Model", {}).get("rich_text", [])
                model = model_rich[0]["plain_text"] if model_rich else None

                notes = generate_basic_maintenance_notes(category, brand, model)
                notion.update_page(
                    page_id,
                    {"Manual Notes": {"rich_text": [{"type": "text", "text": {"content": notes}}]}},
                )
                noted += 1

            name_title = props.get("Name", {}).get("title", [])
            title = name_title[0]["plain_text"] if name_title else "(untitled)"
            items.append({"page_id": page_id, "name": title, "url": r.get("url")})

        return {"ok": True, "count": len(items), "updated": updated, "notes_written": noted, "items": items}
    finally:
        notion.close()


@mcp.tool()
def run_warranty_reminder(within_days: int = 30, write_notes: bool = True) -> dict:
    """
    Find assets whose Warranty End is within N days and mark them for review.
    - Next Action = Review
    - Lifecycle Stage = Replace Soon
    - Optionally write a note into Manual Notes
    """
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)
    try:
        target = (date.today() + timedelta(days=within_days)).isoformat()

        payload = {
            "filter": {
                "and": [
                    {"property": "Warranty End", "date": {"is_not_empty": True}},
                    {"property": "Warranty End", "date": {"on_or_before": target}},
                ]
            }
        }

        res = notion.query_database(s.assets_db_id, payload)

        updated = 0
        noted = 0
        items = []

        for r in res.get("results", []):
            page_id = r["id"]
            props = r.get("properties", {})

            notion.update_page(
                page_id,
                {
                    "Next Action": {"select": {"name": "Review"}},
                    "Lifecycle Stage": {"select": {"name": "Replace Soon"}},
                },
            )
            updated += 1

            if write_notes:
                warranty = props.get("Warranty End", {}).get("date", {})
                warranty_end = warranty.get("start", "N/A")
                note = "\n".join(
                    [
                        "Warranty Reminder",
                        f"- Warranty ends on: {warranty_end}",
                        "",
                        "Suggested actions:",
                        "- Verify purchase proof / invoice",
                        "- Run a quick health check / diagnostics",
                        "- Schedule service before warranty expires (if needed)",
                    ]
                )
                notion.update_page(
                    page_id,
                    {"Manual Notes": {"rich_text": [{"type": "text", "text": {"content": note}}]}},
                )
                noted += 1

            name_title = props.get("Name", {}).get("title", [])
            title = name_title[0]["plain_text"] if name_title else "(untitled)"
            items.append({"page_id": page_id, "name": title, "url": r.get("url")})

        return {"ok": True, "count": len(items), "updated": updated, "notes_written": noted, "items": items}
    finally:
        notion.close()


@mcp.tool()
def complete_maintenance(page_id: str, summary: str | None = None) -> dict:
    """
    Close the loop after maintenance is done.
    - Last Maintenance = today
    - Next Action = cleared (select = None)
    - Lifecycle Stage = Active
    - Optionally write a short log to Notes (simple overwrite)
    """
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)
    try:
        today = date.today().isoformat()

        props = {
            "Last Maintenance": {"date": {"start": today}},
            "Next Action": {"select": None},  # <-- avoid 400 if "None" option doesn't exist
            "Lifecycle Stage": {"select": {"name": "Active"}},
        }

        if summary:
            log_line = f"[{today}] Maintenance completed: {summary}"
            props["Notes"] = {"rich_text": [{"type": "text", "text": {"content": log_line}}]}

        notion.update_page(page_id, props)
        return {"ok": True, "page_id": page_id, "last_maintenance": today}
    finally:
        notion.close()

# Subscriptions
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
def run_subscription_reminder(within_days: int = 14, write_cancel_instructions: bool = True) -> dict:
    """
    For subscriptions renewing within N days (and Active):
    - Set Next Action = Review
    - Optionally write cancel instructions into 'Cancel Instructions'
    - Return total_cost for KPI
    """
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)
    try:
        payload = renewing_soon_filter(within_days)
        res = notion.query_database(s.subscriptions_db_id, payload)

        updated = 0
        noted = 0
        total_cost = 0.0
        items = []

        for r in res.get("results", []):
            page_id = r["id"]
            props = r.get("properties", {})

            # Sum price for KPI
            price = props.get("Price", {}).get("number")
            if isinstance(price, (int, float)):
                total_cost += float(price)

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

        return {
            "ok": True,
            "count": len(items),
            "updated": updated,
            "cancel_notes_written": noted,
            "total_cost": total_cost,
            "items": items,
        }
    finally:
        notion.close()

# Daily Ops / Digest
@mcp.tool()
def daily_run(within_days: int = 14) -> dict:
    """
    One-click daily ops:
    1) Sync asset maintenance dates for Calendar
    2) Mark assets due for maintenance
    3) Warranty reminder
    4) Mark subscriptions renewing soon + write cancel instructions
    """
    sync_res = sync_next_maintenance_dates()
    maint_res = run_maintenance_reminder(within_days, True)
    warranty_res = run_warranty_reminder(30, True)
    sub_res = run_subscription_reminder(within_days, True)
    return {
        "ok": True,
        "sync": sync_res,
        "maintenance": maint_res,
        "warranty": warranty_res,
        "subscriptions": sub_res,
    }


@mcp.tool()
def create_daily_digest(within_days: int = 14) -> dict:
    """
    Run daily ops and create a Notion page under 'Home Ops Hub' as a daily digest report.
    KPI is rendered directly in the report (Option 2A for homepage: manually keep latest link).
    """
    s = get_settings()
    notion = NotionClient(s.notion_token, s.notion_version)

    try:
        results = daily_run(within_days)

        today = date.today().isoformat()
        title = f"Daily Digest — {today}"
        page = notion.create_page_under_page(s.homeops_root_page_id, title)
        page_id = page["id"]

        maint = results.get("maintenance", {})
        subs = results.get("subscriptions", {})
        warr = results.get("warranty", {})
        sync = results.get("sync", {})

        # KPI numbers
        assets_attention = int(maint.get("count", 0) or 0)
        renewals_count = int(subs.get("count", 0) or 0)
        renewal_cost = float(subs.get("total_cost", 0.0) or 0.0)
        warranty_count = int(warr.get("count", 0) or 0)

        blocks: list[dict] = []
        blocks.append(_paragraph("Generated by HomeOps Hub MCP."))
        blocks.append(_divider())

        # KPI Summary (directly in report)
        blocks.append(_heading("KPI Summary", 2))
        blocks.append(_paragraph(f"Assets needing attention (next {within_days} days): {assets_attention}"))
        blocks.append(_paragraph(f"Subscriptions renewing soon (next {within_days} days): {renewals_count}"))
        blocks.append(_paragraph(f"Upcoming renewal cost (next {within_days} days): {renewal_cost:.0f} TWD"))
        blocks.append(_paragraph(f"Warranty expiring soon (next 30 days): {warranty_count}"))
        blocks.append(_divider())

        # Maintenance section
        blocks.append(_heading("Maintenance", 2))
        blocks.append(_paragraph(
            f"Items due within {within_days} days: {maint.get('count', 0)} | "
            f"Updated: {maint.get('updated', 0)} | Notes written: {maint.get('notes_written', 0)}"
        ))
        items = maint.get("items", []) or []
        if items:
            for it in items:
                blocks.append(_bulleted_link(it.get("name", "Asset"), it.get("url", "")))
        else:
            blocks.append(_paragraph("No maintenance actions needed."))
        blocks.append(_divider())

        # Warranty section
        blocks.append(_heading("Warranty", 2))
        blocks.append(_paragraph(
            f"Expiring within 30 days: {warr.get('count', 0)} | "
            f"Updated: {warr.get('updated', 0)} | Notes written: {warr.get('notes_written', 0)}"
        ))
        witems = warr.get("items", []) or []
        if witems:
            for it in witems:
                blocks.append(_bulleted_link(it.get("name", "Asset"), it.get("url", "")))
        else:
            blocks.append(_paragraph("No warranties expiring soon."))
        blocks.append(_divider())

        # Subscriptions section
        blocks.append(_heading("Subscriptions", 2))
        blocks.append(_paragraph(
            f"Renewing within {within_days} days: {subs.get('count', 0)} | "
            f"Updated: {subs.get('updated', 0)} | Cancel instructions written: {subs.get('cancel_notes_written', 0)}"
        ))
        sitems = subs.get("items", []) or []
        if sitems:
            for it in sitems:
                blocks.append(_bulleted_link(it.get("name", "Subscription"), it.get("url", "")))
        else:
            blocks.append(_paragraph("No renewals soon."))
        blocks.append(_divider())

        # Sync summary
        blocks.append(_heading("Sync Summary", 2))
        blocks.append(_paragraph(
            f"Maintenance date sync — Updated: {sync.get('updated', 0)} | Skipped: {sync.get('skipped', 0)} | Errors: {sync.get('errors', 0)}"
        ))

        notion.append_blocks(page_id, blocks)

        return {"ok": True, "digest_page_id": page_id, "digest_url": page.get("url"), "results": results}
    finally:
        notion.close()


def main() -> None:
    # stdio transport (best default for Claude Desktop / Cursor / VS Code MCP configs)
    mcp.run()


if __name__ == "__main__":
    main()