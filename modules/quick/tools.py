import re


class QuickToolsModule:
    name = "quick_tools"

    def process(self, action, text=""):
        text = str(text or "")
        action = str(action or "").strip().lower()

        if action == "uppercase":
            result = text.upper()

        elif action == "lowercase":
            result = text.lower()

        elif action == "clean":
            result = re.sub(r"\s+", " ", text).strip()

        elif action == "count":
            return {
                "success": True,
                "status": "completed",
                "characters": len(text),
                "words": len(text.split()),
                "lines": len(text.splitlines()),
            }

        else:
            return {
                "success": False,
                "status": "invalid_action",
                "message": "Ferramenta rápida não reconhecida.",
            }

        return {
            "success": True,
            "status": "completed",
            "result": result,
        }
