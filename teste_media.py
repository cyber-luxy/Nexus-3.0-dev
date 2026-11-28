import io
import tempfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import app

buffer = io.BytesIO()
Image.new("RGB", (4, 4), (120, 50, 200)).save(buffer, format="PNG")
png = buffer.getvalue()

old_root = app.media_store.root
responses = []

try:
    with tempfile.TemporaryDirectory() as temp:
        app.media_store.root = Path(temp)

        saved = app.media_store.save(
            png, "usuario_1", "conversa_1", "image/png"
        )

        app.app.config["TESTING"] = True
        client = app.app.test_client()
        fake_user = {"is_active": True, "session_version": 0}

        def fake_conversation(conversation_id, user_id):
            if user_id == "usuario_1":
                return {"id": conversation_id, "user_id": user_id}
            return None

        with patch.object(app.database, "get_user", return_value=fake_user), \
             patch.object(app.database, "get_conversation", side_effect=fake_conversation):

            with client.session_transaction() as session:
                session["user_id"] = "usuario_1"
                session["session_version"] = 0

            owner = client.get(saved["url"])
            responses.append(owner)

            with client.session_transaction() as session:
                session["user_id"] = "usuario_2"
                session["session_version"] = 0

            other = client.get(saved["url"])
            responses.append(other)

            with client.session_transaction() as session:
                session.clear()

            anonymous = client.get(saved["url"])
            responses.append(anonymous)

            print("DONO:", owner.status_code, "ESPERADO 200")
            print("OUTRO USUARIO:", other.status_code, "ESPERADO 404")
            print("SEM LOGIN:", anonymous.status_code, "ESPERADO 401")
            print("CONTEUDO PNG:", owner.data == png)

            success = (
                owner.status_code == 200
                and other.status_code == 404
                and anonymous.status_code == 401
                and owner.data == png
            )

            print("RESULTADO:", "OK" if success else "FALHOU")

        for response in responses:
            response.close()

finally:
    app.media_store.root = old_root
    app.database.close_pool()
    print("POOL DO BANCO: ENCERRADO")
