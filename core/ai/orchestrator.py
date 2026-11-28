from core.ai.engine import NexusEngine
from core.ai.router import route_request


class NexusOrchestrator:
    def __init__(self, engine=None):
        self.engine = engine or NexusEngine()

    def classify(
        self,
        message,
        has_image=False,
        has_file=False,
        has_video=False,
        has_audio=False,
    ):
        return route_request(
            message=message,
            has_image=has_image,
            has_file=has_file,
            has_video=has_video,
            has_audio=has_audio,
        )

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
        route = self.classify(
            message,
            has_image,
            has_file,
            has_video,
            has_audio,
        )

        intent = route["intent"]

        if intent in ("chat", "empty"):
            return {
                "success": True,
                "kind": "chat",
                "intent": intent,
                "route": route,
            }

        result = self.engine.process(
            message=message,
            has_image=has_image,
            has_file=has_file,
            has_video=has_video,
            has_audio=has_audio,
            image=image,
            video=video,
            audio=audio,
            document=document,
            audio_operation=audio_operation,
        )

        return {
            **result,
            "kind": "tool",
            "intent": intent,
            "route": route,
        }


orchestrator = NexusOrchestrator()
