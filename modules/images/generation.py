
import base64


class ImageGenerationModule:
    name = "image_generation"

    def __init__(self, registry):
        self.registry = registry

    def generate(self, prompt, **options):
        prompt = str(prompt or "").strip()

        if not prompt:
            return {
                "success": False,
                "status": "invalid_input",
                "message": "A descrição da imagem não pode estar vazia.",
            }

        providers = self.registry.find_by_capability(
            "image_generation"
        )

        if not providers:
            return {
                "success": False,
                "status": "provider_unavailable",
                "message": "Nenhum provedor de geração de imagens está disponível.",
            }

        provider = providers[0]

        try:
            image = provider.generate(
                prompt=prompt,
                **options
            )

            if image.startswith(b"\x89PNG\r\n\x1a\n"):
                image_format = "png"
                mime_type = "image/png"

            elif image.startswith(b"\xff\xd8\xff"):
                image_format = "jpeg"
                mime_type = "image/jpeg"

            else:
                raise ValueError(
                    "O provedor retornou um formato desconhecido."
                )

            return {
                "success": True,
                "status": "completed",
                "provider": provider.name,
                "format": image_format,
                "mime_type": mime_type,
                "size": len(image),
                "image_base64": base64.b64encode(
                    image
                ).decode("ascii"),
            }

        except Exception as error:
            return {
                "success": False,
                "status": "generation_failed",
                "provider": provider.name,
                "message": str(error),
            }
