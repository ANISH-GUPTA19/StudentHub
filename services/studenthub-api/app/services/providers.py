import json
from typing import Protocol

import httpx


class StorageProvider(Protocol):
    async def create_presigned_upload(self, upload_type: str, filename: str, content_type: str) -> dict: ...


class BlobStorageProvider:
    def __init__(self, connection_string: str | None) -> None:
        self.connection_string = connection_string

    async def create_presigned_upload(self, upload_type: str, filename: str, content_type: str) -> dict:
        if not self.connection_string:
            raise RuntimeError("Storage endpoint is not configured")
        return {
            "uploadUrl": f"https://storage.local/presign/{filename}",
            "objectUrl": f"https://storage.local/{upload_type}/{filename}",
        }


class OpenAIProvider:
    """Optional Azure OpenAI / OpenAI chat-completions client with safe structured fallback."""

    def __init__(
        self,
        endpoint: str | None = None,
        api_key: str | None = None,
        deployment: str | None = None,
        openai_api_key: str | None = None,
        openai_model: str = "gpt-4o-mini",
    ) -> None:
        self.endpoint = endpoint.rstrip("/") if endpoint else None
        self.api_key = api_key
        self.deployment = deployment
        self.openai_api_key = openai_api_key
        self.openai_model = openai_model

    @property
    def is_configured(self) -> bool:
        azure_ready = bool(self.endpoint and self.api_key and self.deployment)
        openai_ready = bool(self.openai_api_key)
        return azure_ready or openai_ready

    @property
    def mode_label(self) -> str:
        if self.endpoint and self.api_key and self.deployment:
            return "azure-openai"
        if self.openai_api_key:
            return "openai"
        return "structured-nlp-fallback"

    async def _chat_json(self, system_prompt: str, user_prompt: str, timeout: float = 8.0) -> str | None:
        if not self.is_configured:
            return None

        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.endpoint and self.api_key and self.deployment:
            url = f"{self.endpoint}/openai/deployments/{self.deployment}/chat/completions?api-version=2024-08-01-preview"
            headers["api-key"] = self.api_key
            payload = {
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.1,
                "max_tokens": 400,
                "response_format": {"type": "json_object"},
            }
        else:
            url = "https://api.openai.com/v1/chat/completions"
            headers["Authorization"] = f"Bearer {self.openai_api_key}"
            payload = {
                "model": self.openai_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.1,
                "max_tokens": 400,
                "response_format": {"type": "json_object"},
            }

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                res = await client.post(url, headers=headers, json=payload)
                if res.status_code >= 400:
                    return None
                data = res.json()
                return data["choices"][0]["message"]["content"]
        except Exception:
            return None

    async def extract_requirements(self, message: str, context: dict, history: list[dict]) -> dict | None:
        """Use the configured LLM to parse natural language into structured StudentHub filters."""
        if not self.is_configured:
            return None

        system_prompt = (
            "You are a query parser for StudentHub (student housing, roommates, mess, marketplace, living packages). "
            "Return ONLY valid JSON with keys: "
            "intent (one of: room_search, room_compare, roommate_search, mess_search, combination, product_search, budget_plan, follow_up, greeting), "
            "location (string or null), campus_landmark (string or null), max_budget (number or null), strict_budget (boolean), "
            "max_distance_km (number or null), room_type (Single|Double|Triple|Shared or null), gender (Boys|Girls|Any or null), "
            "amenities (list of strings), hobbies (list of strings), sleep (Early riser|Night owl|Flexible or null), "
            "study (Quiet study|Group study or null), diet (Vegetarian|Non-Vegetarian|Veg & Non-Veg or null), "
            "cleanliness (Very Clean|Clean|Moderate or null), meal_options (list of Breakfast/Lunch/Dinner), "
            "priorities (list from: affordability, safety, location, compatibility, room_quality, food), "
            "product_query (string or null), uses_previous_location (boolean)."
        )
        user_payload = json.dumps(
            {
                "message": message,
                "previous_context": context,
                "recent_history": history[-4:],
            },
            ensure_ascii=False,
        )
        raw = await self._chat_json(system_prompt, user_payload)
        if not raw:
            return None
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None

    async def explain_match(
        self,
        student_name: str,
        shared_interests: list[str] | None = None,
        reasons: list[str] | None = None,
        compatibility: int | None = None,
    ) -> str:
        if reasons:
            summary = "; ".join(reasons[:3])
            score_note = f" ({compatibility}% compatibility)" if compatibility is not None else ""
            return f"{student_name}{score_note}: {summary}."
        if shared_interests:
            return f"Matched with {student_name} on shared interests: {', '.join(shared_interests)}."
        return f"Profile compatibility evaluated against database attributes for {student_name}."
