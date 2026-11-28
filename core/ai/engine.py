from core.ai.router import route_request
from core.providers.registry import ProviderRegistry

from modules.images.generation import ImageGenerationModule
from modules.images.editing import ImageEditingModule
from modules.videos.generation import VideoGenerationModule
from modules.videos.editing import VideoEditingModule
from modules.audio.processing import AudioProcessingModule
from modules.documents.analysis import DocumentAnalysisModule


class NexusEngine:
    def __init__(self, registry=None):
        self.registry = registry or ProviderRegistry()

        self.image_generation = ImageGenerationModule(self.registry)
        self.image_editing = ImageEditingModule(self.registry)
        self.video_generation = VideoGenerationModule(self.registry)
        self.video_editing = VideoEditingModule(self.registry)
        self.audio_processing = AudioProcessingModule(self.registry)
        self.document_analysis = DocumentAnalysisModule(self.registry)

    def process(
        self,
        message,
        has_image=False,
        has_file=False,
        has_video=False,
        has_audio=False,
        image=None,
        video=None,
        audio=None,
        document=None,
        audio_operation="transcription",
    ):
        route = route_request(
            message,
            has_image=has_image,
            has_file=has_file,
            has_video=has_video,
            has_audio=has_audio,
        )

        intent = route["intent"]

        if intent == "image_generation":
            return self.image_generation.generate(message)

        if intent == "image_editing":
            return self.image_editing.edit(image, message)

        if intent == "video_generation":
            return self.video_generation.generate(message)

        if intent == "video_editing":
            return self.video_editing.edit(video, message)

        if intent == "audio_processing":
            return self.audio_processing.process(
                audio=audio,
                prompt=message,
                operation=audio_operation,
            )

        if intent == "document_analysis":
            return self.document_analysis.analyze(
                file=document,
                prompt=message,
            )

        if intent in ("image_analysis", "video_analysis"):
            return {
                "success": False,
                "status": "analysis_not_implemented",
                "intent": intent,
                "message": "O módulo de análise desta mídia ainda não foi implementado.",
            }

        providers = self.registry.find_by_capability(intent)

        return {
            "success": True,
            "message": message,
            "intent": intent,
            "module": route["module"],
            "requires_provider": route["requires_provider"],
            "provider_available": bool(providers),
            "providers": [provider.name for provider in providers],
            "status": "routed",
        }


engine = NexusEngine()
