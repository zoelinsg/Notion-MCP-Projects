# HomeOps Hub (Notion MCP)

* Notion-first ops hub for **assets** (3C/appliances) + **subscriptions**.
* Python MCP tools keep your Notion databases updated and generate a daily digest page.

## Features
- **Assets**
  - Sync formula `Next Maintenance` → date `Next Maintenance Date` (Calendar-ready)
  - Auto-flag items (`Next Action`, `Lifecycle Stage`)
  - Write basic maintenance notes (`Manual Notes`)
  - (Optional) warranty reminder
- **Subscriptions**
  - Find renewals in next N days
  - Set `Next Action = Review`
  - Draft `Cancel Instructions`
- **Daily Digest**
  - Creates `Daily Digest — YYYY-MM-DD` with KPI + action lists + links

## Notion Setup (required properties)

### Assets DB
`Name`(Title), `Category`(Select), `Brand`(Text), `Model`(Text), `Serial Number`(Text),  
`Purchase Date`(Date), `Warranty End`(Date), `Maintenance Interval (days)`(Number), `Last Maintenance`(Date),  
`Next Maintenance`(Formula), `Next Maintenance Date`(Date),  
`Next Action`(Select), `Lifecycle Stage`(Select), `Manual Notes`(Text), `Manual URL`(URL)

**Formula: `Next Maintenance`**
```text
if(
  empty(prop("Last Maintenance")) or empty(prop("Maintenance Interval (days)")),
  "",
  dateAdd(prop("Last Maintenance"), prop("Maintenance Interval (days)"), "days")
)
```
### Subscriptions DB

`Name`(Title), `Vendor`(Text), `Type`(Select), `Plan`(Text), `Billing Cycle`(Select),
`Price`(Number), `Currency`(Select), `Renewal Date`(Date), `Status`(Select),
`Next Action`(Select), `Cancel Instructions`(Text)

### Run (Poetry)
#### Env

Create `.env` from `.env.example`:
```bash
cp .env.example .env
```

`.env` must include:
* NOTION_TOKEN
* NOTION_ASSETS_DB_ID
* NOTION_SUBSCRIPTIONS_DB_ID
* HOMEOPS_ROOT_PAGE_ID
* NOTION_VERSION (optional, default 2022-06-28)

#### Install & run
```bash
poetry install
poetry run python -m homeops_mcp.server
```

### Report (fast)

Generate a report page in Notion:
```bash
poetry run python -c "from homeops_mcp.server import create_daily_digest; print(create_daily_digest(14))"
```

#### Tools (high level)
* create_daily_digest(14) (recommended)
* daily_run(14)
* sync_next_maintenance_dates()
* run_maintenance_reminder(14, True)
* run_subscription_reminder(14, True)
* run_warranty_reminder(30, True) (optional)

#### Security
* Never commit `.env`
* Limit integration access to only required pages/databases

## Demo
[▶ Watch Demo on YouTube](https://youtu.be/uThZ885PJ1U)

[![Demo Video](https://img.youtube.com/vi/uThZ885PJ1U/0.jpg)](https://youtu.be/uThZ885PJ1U)