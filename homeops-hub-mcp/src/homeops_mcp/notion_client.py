from __future__ import annotations
from typing import Any, Dict, List, Optional
import httpx

class NotionClient:
    def __init__(self, token: str, notion_version: str = "2022-06-28"):
        self._client = httpx.Client(
            base_url="https://api.notion.com/v1",
            headers={
                "Authorization": f"Bearer {token}",
                "Notion-Version": notion_version,
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )

    def query_database(self, database_id: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        payload = payload or {}
        r = self._client.post(f"/databases/{database_id}/query", json=payload)
        r.raise_for_status()
        return r.json()

    def create_page(self, database_id: str, properties: Dict[str, Any]) -> Dict[str, Any]:
        r = self._client.post(
            "/pages",
            json={
                "parent": {"database_id": database_id},
                "properties": properties,
            },
        )
        r.raise_for_status()
        return r.json()

    def update_page(self, page_id: str, properties: Dict[str, Any]) -> Dict[str, Any]:
        r = self._client.patch(
            f"/pages/{page_id}",
            json={"properties": properties},
        )
        r.raise_for_status()
        return r.json()

    def create_page_under_page(self, parent_page_id: str, title: str) -> Dict[str, Any]:
        """Create a page whose parent is another page (not a database)."""
        r = self._client.post(
            "/pages",
            json={
                "parent": {"type": "page_id", "page_id": parent_page_id},
                "properties": {
                    "title": {"title": [{"type": "text", "text": {"content": title}}]}
                },
            },
        )
        r.raise_for_status()
        return r.json()

    def append_blocks(self, block_id: str, children: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Append child blocks to a page or block."""
        r = self._client.patch(
            f"/blocks/{block_id}/children",
            json={"children": children},
        )
        r.raise_for_status()
        return r.json()
    
    def close(self) -> None:
        self._client.close()