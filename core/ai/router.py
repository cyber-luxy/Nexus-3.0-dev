import re
import unicodedata


def normalize_text(text):
    text = str(text or "").lower().strip()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(
        c for c in text
        if not unicodedata.combining(c)
    )
    return re.sub(r"\s+", " ", text)


def route_request(
    message,
    has_image=False,
    has_file=False,
    has_video=False,
    has_audio=False,
):
    text = normalize_text(message)

    if not text and not has_image and not has_file and not has_video and not has_audio:
        return {
            "intent": "empty",
            "module": None,
            "requires_provider": False,
        }

    if re.search(r"\b(edite|editar|modifique|modificar)\b.*\b(video|videos)\b", text):
        intent = "video_editing"
        module = "modules.videos.editing"

    elif re.search(r"\b(crie|criar|gere|gerar|produza)\b.*\b(video|videos)\b", text):
        intent = "video_generation"
        module = "modules.videos.generation"

    elif has_video:
        intent = "video_analysis"
        module = "core.ai.engine"

    elif has_image and re.search(r"\b(edite|editar|modifique|remova|substitua)\b", text):
        intent = "image_editing"
        module = "modules.images.editing"

    elif re.search(r"\b(crie|criar|gere|gerar|desenhe)\b.*\b(imagem|imagens|foto|fotos|ilustracao)\b", text):
        intent = "image_generation"
        module = "modules.images.generation"

    elif has_image:
        intent = "image_analysis"
        module = "core.ai.engine"

    elif has_audio or re.search(
         r"\b(audio|voz|microfone|transcricao|transcrever|transcreva|transcrevam)\b",
         text
    ): 
        intent = "audio_processing"
        module = "modules.audio.processing"

    elif has_file:
        intent = "document_analysis"
        module = "modules.documents.analysis"

    elif re.search(r"\b(clipboard|area de transferencia)\b", text):
        intent = "quick_tools"
        module = "modules.quick.tools"

    else:
        intent = "chat"
        module = "core.ai.engine"

    return {
        "intent": intent,
        "module": module,
        "requires_provider": intent not in ("quick_tools",),
    }
