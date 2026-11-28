import json
import time
import re
import os
import urllib.error
import urllib.request

from core.providers.base import BaseProvider



_MOJIBAKE_PATTERN = re.compile(r"[^\x00-\x7F]{2,}")

_MOJIBAKE_MARKERS = (
    "\u00c3", "\u00c2", "\u00e2", "\u00f0",
    "\u00ef\u00bf\u00bd", "\ufffd"
)


def _repair_mojibake(text):
    """Corrige sequ?ncias UTF-8 interpretadas como Latin-1/Windows-1252."""
    if not isinstance(text, str) or not text:
        return text

    def score(value):
        return sum(value.count(marker) for marker in _MOJIBAKE_MARKERS)

    def repair(match):
        fragment = match.group(0)
        original_score = score(fragment)

        if original_score == 0:
            return fragment

        for encoding in ("latin-1", "cp1252"):
            try:
                candidate = fragment.encode(encoding).decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue

            if score(candidate) < original_score:
                return candidate

        return fragment

    return _MOJIBAKE_PATTERN.sub(repair, text)


def _extract_raw_text(value):
    if isinstance(value, str):
        return value

    if isinstance(value, list):
        parts = []

        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                item_text = item.get("text")
                if isinstance(item_text, str):
                    parts.append(item_text)

        return "".join(parts)

    return ""


class AIHordeProvider(BaseProvider):
    name = "aihorde"
    capabilities = ["chat", "text_generation"]

    DEFAULT_BASE_URL = "https://oai.aihorde.net/v1"
    DEFAULT_MODEL = "koboldcpp/Qwen3-1.7B"
    ANONYMOUS_KEY = "0000000000"

    def __init__(self):
        self.base_url = (
            os.getenv("AI_HORDE_BASE_URL", self.DEFAULT_BASE_URL)
            .strip()
            .rstrip("/")
        )

        self.api_key = (
            os.getenv("AI_HORDE_API_KEY", self.ANONYMOUS_KEY)
            .strip()
            or self.ANONYMOUS_KEY
        )

        self.model = (
            os.getenv("AI_HORDE_MODEL", self.DEFAULT_MODEL)
            .strip()
            or self.DEFAULT_MODEL
        )

        try:
            self.timeout = int(
                os.getenv("AI_HORDE_TIMEOUT", "240")
            )
        except ValueError:
            self.timeout = 240

        self.timeout = max(30, min(self.timeout, 600))

    def is_available(self):
        return bool(self.base_url and self.api_key and self.model)

    @staticmethod
    def _extract_text(value):
        return _repair_mojibake(
            _extract_raw_text(value)
        )


    @staticmethod
    def _validate_messages(messages):
        if not isinstance(messages, list) or not messages:
            raise ValueError("A conversa não cont?m mensagens válidas.")

        for message in messages:
            if not isinstance(message, dict):
                continue

            content = message.get("content")

            if isinstance(content, str) and "data:image/" in content.lower():
                raise RuntimeError(
                    "O modelo AI Horde configurado é textual. "
                    "Análise de imagens ainda não está habilitada."
                )

            if isinstance(content, list):
                for part in content:
                    if not isinstance(part, dict):
                        continue

                    if (
                        part.get("type") in {"image_url", "input_image"}
                        or "image_url" in part
                    ):
                        raise RuntimeError(
                            "O modelo AI Horde configurado é textual. "
                            "Análise de imagens ainda não está habilitada."
                        )

    def _get_supported_parameters(self):
        cached = getattr(
            self,
            "_supported_parameters_cache",
            None,
        )

        if cached is not None:
            return cached

        parameters = set()

        request = urllib.request.Request(
            f"{self.base_url}/models",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "application/json",
            },
        )

        try:
            with urllib.request.urlopen(
                request,
                timeout=min(self.timeout, 30),
            ) as response:
                catalog = json.loads(
                    response.read().decode("utf-8")
                )

            for item in catalog.get("data", []):
                if item.get("id") == self.model:
                    supported = item.get(
                        "supported_parameters",
                        [],
                    )

                    if isinstance(supported, list):
                        parameters = {
                            str(value)
                            for value in supported
                        }

                    break

        except Exception as error:
            print(
                "[AI HORDE] Não foi possível consultar "
                "os par?metros do modelo:",
                type(error).__name__,
            )

        self._supported_parameters_cache = parameters
        return parameters


    def _get_chat_candidates(self):
        cached = getattr(self, "_candidate_cache", None)
        cached_at = getattr(self, "_candidate_cache_at", 0)

        if cached is not None and time.monotonic() - cached_at < 10:
            return list(cached)

        if not hasattr(self, "preferred_model"):
            self.preferred_model = self.model

        def fetch_json(url, authenticated=False):
            headers = {
                "User-Agent": "Nexus-3.0-Dev",
                "Accept": "application/json",
            }

            if authenticated:
                headers["Authorization"] = f"Bearer {self.api_key}"

            request = urllib.request.Request(url, headers=headers)

            with urllib.request.urlopen(request, timeout=25) as response:
                return json.loads(response.read().decode("utf-8"))

        try:
            catalog = fetch_json(
                f"{self.base_url}/models",
                authenticated=True,
            )

            statuses = fetch_json(
                "https://aihorde.net/api/v2/status/models?type=text&chat=true"
            )

        except Exception as error:
            raise RuntimeError(
                f"Falha ao consultar modelos AI Horde: {error}"
            ) from error

        valid_ids = {
            item.get("id")
            for item in catalog.get("data", [])
            if isinstance(item, dict) and item.get("id")
        }

        safe_models = {
            'Qwen/Qwen3.8-Flash-Next',
            'koboldcpp/Llama-3.2-3B',
            'koboldcpp/Llama-3.2-3B-Instruct',
            'koboldcpp/Qwen3-1.7B',
            'koboldcpp/Qwen3-14B',
            'koboldcpp/gemma-4-E4B-it',
        }

        candidates = []

        for item in statuses:
            if not isinstance(item, dict):
                continue

            name = str(item.get("name") or "")
            chat = item.get("chat") or {}

            try:
                workers = int(chat.get("workers", 0))
                context = int(chat.get("max_context_length", 0))
                max_output = int(chat.get("max_length", 0))
                eta = float(item.get("eta", 0))
                queue = float(item.get("queued", 0))
            except (TypeError, ValueError):
                continue

            if name not in valid_ids:
                continue

                if name not in safe_models:
                    continue

            if workers <= 0:
                continue

            if context < 6144 or max_output < 128:
                continue

            if name not in safe_models:
                continue

            candidates.append({
                "name": name,
                "workers": workers,
                "context": context,
                "max_output": max_output,
                "eta": eta,
                "queue": queue,
            })

        candidates.sort(
            key=lambda item: (
                item["eta"],
                item["queue"],
                item["name"] != self.preferred_model,
                -item["workers"],
                -item["context"],
            )
        )

        self._candidate_cache = candidates
        self._candidate_cache_at = time.monotonic()

        if not candidates:
            raise RuntimeError(
                "Nenhum modelo compatível possui trabalhadores online."
            )

        return list(candidates)


    def prepare_model(self):
        candidates = self._get_chat_candidates()
        selected = candidates[0]

        self.model = selected["name"]
        self._active_model_metadata = selected

        print(
            "[AI HORDE] Modelo selecionado:",
            self.model,
            "| contexto:", selected["context"],
            "| fila:", selected["queue"],
            "| ETA:", selected["eta"],
        )

        return self.model


    def _is_retryable_model_error(self, error):
        message = str(error).lower()

        return any(term in message for term in (
            "no_eligible_worker",
            "no online worker",
            "no worker is currently serving",
            "unknownchatmodel",
            "unknown chat model",
            "promptexceedscontext",
            "prompt exceeds",
            "http 503",
            "http 404",
            "http 429",
            "temporarily",
            "overloaded",
        ))


    def _build_payload(
        self,
        messages,
        max_tokens,
        stream,
        model_metadata=None,
    ):
        self._validate_messages(messages)

        metadata = model_metadata or getattr(
            self,
            "_active_model_metadata",
            {},
        )

        try:
            limit = int(max_tokens)
        except (TypeError, ValueError):
            limit = 900

        maximum = metadata.get("max_output", 900)
        limit = max(16, min(limit, maximum, 900))

        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": limit,
            "stream": bool(stream),
            "horde": {
                "include_reasoning": False,
            },
        }

        supported = self._get_supported_parameters()

        if "reasoning_effort" in supported:
            payload["reasoning_effort"] = "none"

        return payload



    def _open(self, payload):
        body = json.dumps(
            payload,
            ensure_ascii=False,
        ).encode("utf-8")

        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": (
                    "text/event-stream"
                    if payload.get("stream")
                    else "application/json"
                ),
            },
            method="POST",
        )

        try:
            return urllib.request.urlopen(
                request,
                timeout=self.timeout,
            )

        except urllib.error.HTTPError as error:
            details = error.read().decode(
                "utf-8", errors="replace"
            )[:700]

            raise RuntimeError(
                f"AI Horde HTTP {error.code}: {details}"
            ) from error

        except urllib.error.URLError as error:
            raise RuntimeError(
                f"Falha de conexão com AI Horde: {error.reason}"
            ) from error

    def generate(self, messages=None, max_tokens=900, **kwargs):
        candidates = self._get_chat_candidates()
        errors = []

        for candidate in candidates[:6]:
            self.model = candidate["name"]
            self._active_model_metadata = candidate

            payload = self._build_payload(
                messages,
                max_tokens,
                stream=False,
                model_metadata=candidate,
            )

            try:
                with self._open(payload) as response:
                    result = json.loads(
                        response.read().decode("utf-8")
                    )

                if result.get("error"):
                    raise RuntimeError(str(result["error"]))

                choices = result.get("choices") or []

                if not choices:
                    raise RuntimeError("Resposta sem escolhas.")

                message = choices[0].get("message") or {}
                content = self._extract_text(
                    message.get("content")
                ).strip()

                if not content:
                    raise RuntimeError("Resposta vazia.")

                print("[AI HORDE] Resposta concluída:", self.model)

                return content

            except Exception as error:
                if not self._is_retryable_model_error(error):
                    raise

                errors.append(
                    f"{self.model}: {str(error)[:160]}"
                )

                print(
                    "[AI HORDE] Modelo indisponível:",
                    self.model,
                    "| tentando alternativa...",
                )

        raise RuntimeError(
            "Nenhum modelo conseguiu responder. "
            + " || ".join(errors)
        )


    def stream(self, messages=None, max_tokens=900, **kwargs):
        candidates = self._get_chat_candidates()
        errors = []

        for candidate in candidates[:6]:
            self.model = candidate["name"]
            self._active_model_metadata = candidate

            payload = self._build_payload(
                messages,
                max_tokens,
                stream=True,
                model_metadata=candidate,
            )

            emitted = False
            pending_text = ""

            try:
                with self._open(payload) as response:
                    for raw_line in response:
                        line = raw_line.decode(
                            "utf-8", errors="replace"
                        ).strip()

                        if not line.startswith("data:"):
                            continue

                        data = line[5:].strip()

                        if not data:
                            continue

                        if data == "[DONE]":
                            break

                        try:
                            event = json.loads(data)
                        except json.JSONDecodeError:
                            continue

                        if event.get("error"):
                            raise RuntimeError(str(event["error"]))

                        for choice in event.get("choices") or []:
                            delta = choice.get("delta") or {}

                            content = _extract_raw_text(
                                delta.get("content")
                            )

                            if not content:
                                continue

                            pending_text += content

                            # Preserva caracteres divididos entre partes.
                            last_ascii = -1

                            for index, character in enumerate(pending_text):
                                if ord(character) < 128:
                                    last_ascii = index

                            if last_ascii >= 0:
                                ready = pending_text[:last_ascii + 1]
                                pending_text = pending_text[last_ascii + 1:]

                                ready = _repair_mojibake(ready)

                                if ready:
                                    emitted = True
                                    yield ready

                if pending_text:
                    ready = _repair_mojibake(pending_text)

                    if ready:
                        emitted = True
                        yield ready

                if emitted:
                    print("[AI HORDE] Streaming concluído:", self.model)
                    return

                raise RuntimeError("Streaming encerrou sem texto.")

            except GeneratorExit:
                raise

            except Exception as error:
                if emitted or not self._is_retryable_model_error(error):
                    raise

                errors.append(
                    f"{self.model}: {str(error)[:160]}"
                )

                print(
                    "[AI HORDE] Streaming indisponível:",
                    self.model,
                    "| tentando alternativa...",
                )

        raise RuntimeError(
            "Todos os modelos de streaming falharam. "
            + " || ".join(errors)
        )


