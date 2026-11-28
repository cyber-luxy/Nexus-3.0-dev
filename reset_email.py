
import os
import json
import urllib.request
import urllib.error


EMAILJS_API_URL = "https://api.emailjs.com/api/v1.0/email/send"


def send_password_reset_email(email, reset_url):
    service_id = os.getenv("EMAILJS_SERVICE_ID", "").strip()
    template_id = os.getenv("EMAILJS_TEMPLATE_ID", "").strip()
    public_key = os.getenv("EMAILJS_PUBLIC_KEY", "").strip()
    private_key = os.getenv("EMAILJS_PRIVATE_KEY", "").strip()

    if not all([service_id, template_id, public_key, private_key]):
        raise RuntimeError("Configuracao do EmailJS incompleta.")

    if not reset_url.startswith(("https://", "http://127.0.0.1:")):
        raise ValueError("URL de recuperacao invalida.")

    payload = {
        "service_id": service_id,
        "template_id": template_id,
        "user_id": public_key,
        "accessToken": private_key,
        "template_params": {
            "email": email,
            "link": reset_url
        }
    }

    request = urllib.request.Request(
        EMAILJS_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "NEXUS-3.0/1.0"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            if response.status != 200:
                raise RuntimeError("EmailJS nao confirmou o envio.")
            return True

    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"EmailJS recusou o envio (HTTP {error.code})."
        ) from error
