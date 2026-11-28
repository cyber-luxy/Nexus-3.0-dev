class AudioProcessingModule:
    name = "audio_processing"

    def __init__(self, registry):
        self.registry = registry

    def process(self, audio, prompt="", operation="transcription", **options):
        if audio is None:
            return {
                "success": False,
                "status": "missing_audio",
                "message": "Envie um arquivo de áudio.",
            }

        prompt = str(prompt or "").strip()
        operation = str(operation or "").strip().lower()

        allowed_operations = (
            "transcription",
            "analysis",
            "processing",
        )

        if operation not in allowed_operations:
            return {
                "success": False,
                "status": "invalid_operation",
                "message": "Operação de áudio não reconhecida.",
            }

        if operation == "analysis" and not prompt:
            return {
                "success": False,
                "status": "invalid_input",
                "message": "Descreva o que deseja analisar.",
            }

        capability = "audio_" + operation

        providers = self.registry.find_by_capability(capability)

        if not providers:
            return {
                "success": False,
                "status": "provider_unavailable",
                "message": "Nenhum provedor disponível para esta operação de áudio.",
            }

        provider = providers[0]

        try:
            result = provider.generate(
                audio=audio,
                prompt=prompt,
                operation=operation,
                **options
            )

            return {
                "success": True,
                "status": "completed",
                "provider": provider.name,
                "operation": operation,
                "result": result,
            }

        except Exception as error:
            return {
                "success": False,
                "status": "processing_failed",
                "provider": provider.name,
                "message": str(error),
            }
