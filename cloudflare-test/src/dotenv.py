"""No Worker as variaveis vem de .dev.vars / secrets; load_dotenv nao precisa fazer nada."""

def load_dotenv(*args, **kwargs):
    return False

def find_dotenv(*args, **kwargs):
    return ""

def dotenv_values(*args, **kwargs):
    return {}