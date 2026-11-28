
import base64
import os

import requests

from core.providers.base import BaseProvider


class CloudflareProvider(BaseProvider):
    name = "cloudflare"
    capabilities = ["image_generation"]

    MODEL = "@cf/black-forest-labs/flux-1-schnell"

    def __init__(self):
        self.account_id = os.getenv(
            "CLOUDFLARE_ACCOUNT_ID", ""
        ).strip()

        self.api_token = os.getenv(
            "CLOUDFLARE_API_TOKEN", ""
        ).strip()

    def is_available(self):
        return bool(self.account_id and self.api_token)

    def generate(self, prompt, **kwargs):
        if not self.is_available():
            raise RuntimeError(
                "Credenciais Cloudflare não configuradas."
            )

        prompt = str(prompt or "").strip()

        if not prompt:
            raise ValueError("A descrição está vazia.")

        if len(prompt) > 2048:
            raise ValueError("A descrição ultrapassa 2048 caracteres.")

        url = (
            "https://api.cloudflare.com/client/v4/accounts/"
            f"{self.account_id}/ai/run/{self.MODEL}"
        )

        response = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {self.api_token}",
                "Content-Type": "application/json",
            },
            json={"prompt": prompt},
            timeout=180,
        )

        response.raise_for_status()

        data = response.json()

        if not data.get("success"):
            raise RuntimeError(
                f"Falha na Cloudflare: {data.get('errors', [])}"
            )

        result = data.get("result") or {}
        image_base64 = result.get("image")

        if not image_base64:
            raise RuntimeError(
                "A resposta não contém uma imagem."
            )

        image = base64.b64decode(
            image_base64,
            validate=True,
        )

        if image.startswith(b"\x89PNG\r\n\x1a\n"):
            image_format = "PNG"

        elif image.startswith(b"\xff\xd8\xff"):
            image_format = "JPEG"

        else:
            raise ValueError(
                "Formato de imagem não reconhecido."
            )

        return image
