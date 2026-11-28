import json
import uuid

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MEDIA_ROOT = PROJECT_ROOT / "data" / "generated"

ALLOWED_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "audio/mpeg": ".mp3",
    "audio/wav": ".wav",
    "audio/ogg": ".ogg",
    "audio/webm": ".webm",
}

MAX_MEDIA_SIZE = 100 * 1024 * 1024


def validate_media(content, mime_type):
    if mime_type == "image/png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")

    if mime_type == "image/jpeg":
        return content.startswith(b"\xff\xd8\xff")

    if mime_type == "image/webp":
        return (
            len(content) >= 12
            and content[:4] == b"RIFF"
            and content[8:12] == b"WEBP"
        )

    if mime_type == "video/mp4":
        return len(content) >= 8 and content[4:8] == b"ftyp"

    if mime_type in ("video/webm", "audio/webm"):
        return content.startswith(b"\x1a\x45\xdf\xa3")

    if mime_type == "audio/wav":
        return (
            len(content) >= 12
            and content[:4] == b"RIFF"
            and content[8:12] == b"WAVE"
        )

    if mime_type == "audio/ogg":
        return content.startswith(b"OggS")

    if mime_type == "audio/mpeg":
        return (
            content.startswith(b"ID3")
            or (
                len(content) >= 2
                and content[0] == 0xFF
                and (content[1] & 0xE0) == 0xE0
            )
        )

    return False


class MediaStore:
    def __init__(self, root=None):
        self.root = Path(root or MEDIA_ROOT).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, content, user_id, conversation_id, mime_type):
        if not isinstance(content, bytes) or not content:
            raise ValueError("Conteúdo de mídia inválido.")

        if len(content) > MAX_MEDIA_SIZE:
            raise ValueError("Arquivo ultrapassa o limite permitido.")

        mime_type = str(mime_type or "").lower().strip()
        extension = ALLOWED_TYPES.get(mime_type)

        if not extension:
            raise ValueError("Formato de mídia não permitido.")

        if not validate_media(content, mime_type):
            raise ValueError("O conteúdo não corresponde ao formato informado.")

        media_id = str(uuid.uuid4())
        file_path = self.root / f"{media_id}{extension}"
        metadata_path = self.root / f"{media_id}.json"

        metadata = {
            "id": media_id,
            "user_id": str(user_id),
            "conversation_id": str(conversation_id),
            "mime_type": mime_type,
            "extension": extension,
            "size": len(content),
        }

        try:
            file_path.write_bytes(content)
            metadata_path.write_text(
                json.dumps(metadata, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            file_path.unlink(missing_ok=True)
            metadata_path.unlink(missing_ok=True)
            raise

        return {
            "id": media_id,
            "mime_type": mime_type,
            "size": len(content),
            "url": f"/api/media/{media_id}",
        }

    def get(self, media_id, user_id):
        try:
            media_id = str(uuid.UUID(str(media_id)))
        except (ValueError, TypeError, AttributeError):
            return None

        metadata_path = self.root / f"{media_id}.json"

        if not metadata_path.is_file():
            return None

        try:
            metadata = json.loads(
                metadata_path.read_text(encoding="utf-8")
            )
        except (OSError, json.JSONDecodeError):
            return None

        if metadata.get("id") != media_id:
            return None

        if metadata.get("user_id") != str(user_id):
            return None

        extension = metadata.get("extension")
        mime_type = metadata.get("mime_type")

        if ALLOWED_TYPES.get(mime_type) != extension:
            return None

        file_path = self.root / f"{media_id}{extension}"

        if not file_path.is_file():
            return None

        return {
            "metadata": metadata,
            "path": file_path,
        }


media_store = MediaStore()
