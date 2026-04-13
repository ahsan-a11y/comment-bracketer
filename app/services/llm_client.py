import base64
import json
import logging
from openai import AsyncOpenAI
from app.config import get_settings

logger = logging.getLogger(__name__)


class LLMClient:
    def __init__(self):
        settings = get_settings()
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.openai_model
        self.vision_model = settings.openai_vision_model
        self.temperature = settings.llm_temperature

    def _supports_temperature(self, model: str) -> bool:
        """GPT-5+ models only support default temperature."""
        return not model.startswith("gpt-5")

    async def complete_text(
        self,
        system_prompt: str,
        user_content: str,
        model: str | None = None,
        json_mode: bool = True,
    ) -> dict | str:
        model = model or self.model
        kwargs = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }
        if self._supports_temperature(model):
            kwargs["temperature"] = self.temperature
            kwargs["seed"] = 42
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        logger.info(f"LLM text call: model={model}, prompt_len={len(user_content)}")
        response = await self.client.chat.completions.create(**kwargs)
        content = response.choices[0].message.content

        if json_mode:
            return json.loads(content)
        return content

    async def complete_vision(
        self,
        system_prompt: str,
        images: list[bytes],
        user_content: str = "Extract all text from this scanned document page. Preserve the original structure, headings, numbered lists, and paragraph breaks. Return only the extracted text, no commentary.",
        model: str | None = None,
    ) -> str:
        model = model or self.vision_model
        image_contents = []
        for img_bytes in images:
            b64 = base64.b64encode(img_bytes).decode("utf-8")
            image_contents.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{b64}", "detail": "high"},
                }
            )

        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_content},
                    *image_contents,
                ],
            },
        ]

        token_param = "max_completion_tokens" if model.startswith("gpt-5") else "max_tokens"
        kwargs = {
            "model": model,
            "messages": messages,
            token_param: 4096,
        }
        if self._supports_temperature(model):
            kwargs["temperature"] = self.temperature

        logger.info(f"LLM vision call: model={model}, num_images={len(images)}")
        response = await self.client.chat.completions.create(**kwargs)
        return response.choices[0].message.content
