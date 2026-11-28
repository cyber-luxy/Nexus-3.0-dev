class DocumentAnalysisModule:
    name = "document_analysis"

    def __init__(self, registry):
        self.registry = registry

    def analyze(self, file, prompt="Resuma este documento", **options):
        if file is None:
            return {
                "success": False,
                "status": "missing_file",
                "message": "Envie um documento para analisar.",
            }

        prompt = str(prompt or "").strip()

        if not prompt:
            return {
                "success": False,
                "status": "invalid_input",
                "message": "Descreva o que deseja fazer com o documento.",
            }

        providers = self.registry.find_by_capability(
            "document_analysis"
        )

        if not providers:
            return {
                "success": False,
                "status": "provider_unavailable",
                "message": "Nenhum provedor de análise de documentos está disponível.",
            }

        provider = providers[0]

        try:
            result = provider.generate(
                file=file,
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
                "status": "analysis_failed",
                "provider": provider.name,
                "message": str(error),
            }
