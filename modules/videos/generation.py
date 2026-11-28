class VideoGenerationModule:
    name = "video_generation"

    def __init__(self, registry):
        self.registry = registry

    def generate(self, prompt, **options):
        prompt = str(prompt or "").strip()

        if not prompt:
            return {
                "success": False,
                "status": "invalid_input",
                "message": "A descrição do vídeo não pode estar vazia.",
            }

        providers = self.registry.find_by_capability(
            "video_generation"
        )

        if not providers:
            return {
                "success": False,
                "status": "provider_unavailable",
                "message": "Nenhum provedor de geração de vídeos está disponível.",
            }

        provider = providers[0]

        try:
            result = provider.generate(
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
