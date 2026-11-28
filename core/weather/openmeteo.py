import json
import re
import time
import urllib.parse
import urllib.request

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
USER_AGENT = "Nexus-3.0-Weather/1.0"
_CACHE = {}
_CACHE_TTL = 600

CURRENT_FIELDS = ",".join([
    "temperature_2m", "relative_humidity_2m", "apparent_temperature",
    "is_day", "precipitation", "weather_code", "cloud_cover",
    "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m",
])
DAILY_FIELDS = ",".join([
    "weather_code", "temperature_2m_max", "temperature_2m_min",
    "precipitation_probability_max", "precipitation_sum", "sunrise", "sunset",
])


def _request_json(url, timeout=18):
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return json.loads(response.read().decode(charset))


def _clean_city(value):
    value = re.sub(r"\s+", " ", str(value or "")).strip(" \t\r\n.,!?")
    value = re.sub(
        r"\s+(agora|hoje|amanh(?:ã|a)|neste momento|nesse momento|no momento|"
        r"por favor|por gentileza)$",
        "", value, flags=re.IGNORECASE,
    )
    return value.strip(" \t\r\n.,!?")[:100]


def extract_city(message):
    patterns = [
        r"\bno município de\s+(.+?)(?:[?!.,]|$)",
        r"\bna cidade de\s+(.+?)(?:[?!.,]|$)",
        r"\b(?:em|de|para|na|no)\s+(.+?)(?:[?!.,]|$)",
    ]
    for pattern in patterns:
        match = re.search(pattern, str(message or ""), flags=re.IGNORECASE)
        if match:
            city = _clean_city(match.group(1))
            if city and city.lower() not in {
                "aqui", "perto de mim", "minha localização",
                "minha cidade", "onde estou",
            }:
                return city
    return None


def is_weather_request(message):
    return bool(re.search(
        r"\b(tempo|clima|temperatura|graus|previs(?:ã|a)o|chover|chuva|"
        r"vento|umidade|sens(?:açã|aca)o t(?:é|e)rmica|sensacao termica)\b",
        str(message or "").lower(),
    ))


def _geocode(city):
    city = re.sub(r"[?!.,;:]+$", "", str(city)).strip()
    city = re.sub(r"\s+", " ", city)

    if not city:
        raise ValueError("Informe o nome de uma cidade.")

    key = "geo:" + city.casefold()
    cached = _CACHE.get(key)
    if cached and time.time() - cached[0] < _CACHE_TTL:
        return cached[1]

    base_params = {
        "name": city,
        "count": 10,
        "language": "pt",
        "format": "json",
    }

    params = dict(base_params)
    params["countryCode"] = "BR"

    data = _request_json(
        GEOCODING_URL + "?" + urllib.parse.urlencode(params)
    )
    results = data.get("results") or []

    if not results:
        data = _request_json(
            GEOCODING_URL + "?" + urllib.parse.urlencode(base_params)
        )
        results = data.get("results") or []

    if not results:
        raise ValueError(
            "Não encontrei essa cidade. Confira o nome ou informe também o estado."
        )

    city_norm = city.casefold()

    results.sort(key=lambda item: (
        str(item.get("country_code", "")).upper() != "BR",
        str(item.get("admin1", "")).casefold() != "rio de janeiro",
        str(item.get("name", "")).casefold() != city_norm,
        -int(item.get("population") or 0),
    ))

    item = results[0]

    place = {
        "name": item.get("name") or city,
        "admin1": item.get("admin1") or "",
        "country": item.get("country") or "",
        "latitude": float(item["latitude"]),
        "longitude": float(item["longitude"]),
        "timezone": item.get("timezone") or "auto",
    }

    _CACHE[key] = (time.time(), place)
    return place


def _forecast(place):
    key = f"weather:{place['latitude']:.3f}:{place['longitude']:.3f}"
    cached = _CACHE.get(key)
    if cached and time.time() - cached[0] < 300:
        return cached[1]

    params = urllib.parse.urlencode({
        "latitude": place["latitude"],
        "longitude": place["longitude"],
        "current": CURRENT_FIELDS,
        "daily": DAILY_FIELDS,
        "forecast_days": 3,
        "timezone": "auto",
        "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
        "precipitation_unit": "mm",
    })
    data = _request_json(FORECAST_URL + "?" + params)
    if not data.get("current"):
        raise RuntimeError("A API não retornou as condiçóes atuais.")
    _CACHE[key] = (time.time(), data)
    return data


def _weather_description(code):
    code = int(code or 0)
    if code == 0:
        return "céu limpo"
    if code in (1, 2):
        return "parcialmente nublado"
    if code == 3:
        return "nublado"
    if code in (45, 48):
        return "neblina"
    if code in (51, 53, 55, 56, 57):
        return "garoa"
    if code in (61, 63, 65, 66, 67):
        return "chuva"
    if code in (71, 73, 75, 77):
        return "neve"
    if code in (80, 81, 82):
        return "pancadas de chuva"
    if code in (85, 86):
        return "pancadas de neve"
    if code in (95, 96, 99):
        return "trovoadas"
    return "condição variãvel"


def _wind_direction(degrees):
    directions = ["N", "NE", "L", "SE", "S", "SO", "O", "NO"]
    return directions[int((float(degrees or 0) + 22.5) // 45) % 8]


def _number(value, digits=0):
    if value is None:
        return "?"
    return f"{float(value):.{digits}f}".replace(".", ",")


def get_weather_reply(message):
    if not is_weather_request(message):
        return None

    city = extract_city(message)
    if not city:
        return (
            "Consigo consultar o clima! Qual cidade você quer verificar? "
            "Exemplo: Quantos graus estão fazendo em São Gon?alo?"
        )

    try:
        place = _geocode(city)
        data = _forecast(place)
        current = data["current"]
        daily = data.get("daily") or {}

        location_parts = [place["name"]]
        if place["admin1"]:
            location_parts.append(place["admin1"])
        if place["country"]:
            location_parts.append(place["country"])
        location_label = " \u2014 ".join(location_parts)

        lines = [
            f"🌤 **Clima em {location_label}**",
            f"**Agora:** {_number(current.get('temperature_2m'))} \u00b0C \u2014 "
            f"{_weather_description(current.get('weather_code'))}.",
            f"**Sensação térmica:** {_number(current.get('apparent_temperature'))} °C.",
            f"**Umidade:** {_number(current.get('relative_humidity_2m'))}%.",
            f"**Vento:** {_number(current.get('wind_speed_10m'))} km/h, "
            f"direção {_wind_direction(current.get('wind_direction_10m'))} "
            f"(rajadas de {_number(current.get('wind_gusts_10m'))} km/h).",
            f"**Precipitação atual:** {_number(current.get('precipitation'), 1)} mm.",
        ]

        dates = daily.get("time") or []
        highs = daily.get("temperature_2m_max") or []
        lows = daily.get("temperature_2m_min") or []
        chances = daily.get("precipitation_probability_max") or []
        rain_sums = daily.get("precipitation_sum") or []
        codes = daily.get("weather_code") or []

        if dates:
            lines.extend(["", "**Previsão:**"])
            for index in range(min(2, len(dates))):
                label = "Hoje" if index == 0 else "Amanhã"
                high = highs[index] if index < len(highs) else None
                low = lows[index] if index < len(lows) else None
                chance = chances[index] if index < len(chances) else None
                rain = rain_sums[index] if index < len(rain_sums) else None
                code = codes[index] if index < len(codes) else 0
                lines.append(
                    f"- **{label}:** {_weather_description(code)}; "
                    f"m\u00ednima de {_number(low)} \u00b0C, m\u00e1xima de {_number(high)} \u00b0C; "
                    f"chance m\u00e1xima de chuva: {_number(chance)}%; "
                    f"precipitação prevista: {_number(rain, 1)} mm."
                )

        lines.extend([
            "",
            f"<sub>Fonte: Open-Meteo \u2014 Atualizado em {current.get('time', 'hor\u00e1rio n\u00e3o informado')}.</sub>",
        ])
        return "\n".join(lines)

    except Exception as error:
        print("[NEXUS WEATHER]", type(error).__name__, str(error)[:250])
        return (
            "Não consegui consultar o clima agora. A fonte meteorológica "
            "pode estar temporariamente indisponível. Tente novamente em instantes."
        )
