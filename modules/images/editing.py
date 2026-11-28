class ImageEditingModule:
    name = "image_editing"

    def __init__(self, registry):
        self.registry = registry

    def edit(self, image, prompt, **options):
        if image is None:
            return {
                "success": False,
                "status": "missing_image",
                "message": "Envie uma imagem para editar.",
            }

        prompt = str(prompt or "").strip()

        if not prompt:
            return {
                "success": False,
                "status": "invalid_input",
                "message": "Descreva a edição desejada.",
            }

        providers = self.registry.find_by_capability(
            "image_editing"
        )

        if not providers:
            return {
                "success": False,
                "status": "provider_unavailable",
                "message": "Nenhum provedor de edição de imagens está disponível.",
            }

        provider = providers[0]

        try:
            result = provider.generate(
                image=image,
                prompt=prompt,
                **options
            )

            return {
                "success": True,
                "status": "completed",
                "provider": provider.name,
                "result": result,
            }

        except Exception as error:
            return {
                "success": False,
                "status": "generation_failed",
                "provider": provider.name,
                "message": str(error),
            }
