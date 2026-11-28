class VideoEditingModule:
    name = "video_editing"

    def __init__(self, registry):
        self.registry = registry

    def edit(self, video, prompt, **options):
        if video is None:
            return {
                "success": False,
                "status": "missing_video",
                "message": "Envie um vídeo para editar.",
            }

        prompt = str(prompt or "").strip()

        if not prompt:
            return {
                "success": False,
                "status": "invalid_input",
                "message": "Descreva a edição desejada.",
            }

        providers = self.registry.find_by_capability(
            "video_editing"
        )

        if not providers:
            return {
                "success": False,
                "status": "provider_unavailable",
                "message": "Nenhum provedor de edição de vídeos está disponível.",
            }

        provider = providers[0]

        try:
            result = provider.generate(
                video=video,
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
                "status": "editing_failed",
                "provider": provider.name,
                "message": str(error),
            }
