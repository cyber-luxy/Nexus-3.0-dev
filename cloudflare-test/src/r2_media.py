"""MediaStore em R2 (mesma API do core.storage.media_store.MediaStore)."""
import json
import os
import uuid

import js
from pyodide.ffi import run_sync, to_js

_TMP = "/tmp/nexus_media"


def _opts(d):
    return to_js(d, dict_converter=js.Object.fromEntries)


class R2MediaStore:
    def __init__(self, bucket, allowed_types, validate, max_size):
        self.bucket = bucket
        self.allowed = allowed_types
        self.validate = validate
        self.max_size = max_size
        os.makedirs(_TMP, exist_ok=True)

    def _need_bucket(self):
        if not self.bucket:
            raise RuntimeError("Binding R2 'MEDIA' nao configurado no wrangler.")

    def save(self, content, user_id, conversation_id, mime_type):
        self._need_bucket()
        if not isinstance(content, bytes) or not content:
            raise ValueError("Conteúdo de mídia inválido.")
        if len(content) > self.max_size:
            raise ValueError("Arquivo ultrapassa o limite permitido.")
        mime_type = str(mime_type or "").lower().strip()
        extension = self.allowed.get(mime_type)
        if not extension:
            raise ValueError("Formato de mídia não permitido.")
        if not self.validate(content, mime_type):
            raise ValueError("O conteúdo não corresponde ao formato informado.")

        media_id = str(uuid.uuid4())
        metadata = {
            "id": media_id, "user_id": str(user_id), "conversation_id": str(conversation_id),
            "mime_type": mime_type, "extension": extension, "size": len(content),
        }
        try:
            run_sync(self.bucket.put(media_id + extension, to_js(content),
                                     _opts({"httpMetadata": {"contentType": mime_type}})))
            run_sync(self.bucket.put(media_id + ".json", json.dumps(metadata, ensure_ascii=False)))
        except Exception:
            for k in (media_id + extension, media_id + ".json"):
                try:
                    run_sync(self.bucket.delete(k))
                except Exception:
                    pass
            raise
        return {"id": media_id, "mime_type": mime_type, "size": len(content),
                "url": "/api/media/" + media_id}

    def get(self, media_id, user_id):
        self._need_bucket()
        try:
            media_id = str(uuid.UUID(str(media_id)))
        except (ValueError, TypeError, AttributeError):
            return None

        meta_obj = run_sync(self.bucket.get(media_id + ".json"))
        if not meta_obj:
            return None
        try:
            metadata = json.loads(run_sync(meta_obj.text()))
        except ValueError:
            return None

        if metadata.get("id") != media_id or metadata.get("user_id") != str(user_id):
            return None
        extension, mime_type = metadata.get("extension"), metadata.get("mime_type")
        if self.allowed.get(mime_type) != extension:
            return None

        path = os.path.join(_TMP, media_id + extension)
        if not os.path.isfile(path):
            obj = run_sync(self.bucket.get(media_id + extension))
            if not obj:
                return None
            data = run_sync(obj.arrayBuffer()).to_bytes()
            with open(path, "wb") as f:
                f.write(data)
            self._prune()
        return {"metadata": metadata, "path": path}

    @staticmethod
    def _prune(keep=15):
        try:
            files = sorted((os.path.join(_TMP, n) for n in os.listdir(_TMP)),
                           key=os.path.getmtime, reverse=True)
            for old in files[keep:]:
                os.remove(old)
        except OSError:
            pass