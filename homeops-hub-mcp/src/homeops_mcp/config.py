from dataclasses import dataclass
import os
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class Settings:
    notion_token: str
    assets_db_id: str
    subscriptions_db_id: str
    homeops_root_page_id: str
    notion_version: str = "2022-06-28"

def get_settings() -> Settings:
    token = os.getenv("NOTION_TOKEN", "").strip()
    assets = os.getenv("NOTION_ASSETS_DB_ID", "").strip().replace("-", "")
    subs = os.getenv("NOTION_SUBSCRIPTIONS_DB_ID", "").strip().replace("-", "")
    root = os.getenv("HOMEOPS_ROOT_PAGE_ID", "").strip().replace("-", "")
    version = os.getenv("NOTION_VERSION", "2022-06-28").strip()

    if not token:
        raise RuntimeError("NOTION_TOKEN is missing in .env")
    if not assets:
        raise RuntimeError("NOTION_ASSETS_DB_ID is missing in .env")
    if not subs:
        raise RuntimeError("NOTION_SUBSCRIPTIONS_DB_ID is missing in .env")
    if not root:
        raise RuntimeError("HOMEOPS_ROOT_PAGE_ID is missing in .env")

    return Settings(
        notion_token=token,
        assets_db_id=assets,
        subscriptions_db_id=subs,
        homeops_root_page_id=root,
        notion_version=version,
    )