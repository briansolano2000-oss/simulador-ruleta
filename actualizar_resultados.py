import json
import re
from datetime import datetime, timezone, timedelta
from html import unescape
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

FUENTES = {
    "lotto_activo": "https://www.lottoactivo.com/resultados/animalitos/",
    "selva_plus": "https://www.selvaplus.com/",
    "granjita": "https://lagranjita.com/",
    # Lotto Rey omitido mientras la web esté caída; conserva lo que haya en resultados.json
}

HORARIOS = [
    "08:00 AM", "09:00 AM", "10:00 AM", "11:00 AM",
    "12:00 PM", "01:00 PM", "02:00 PM", "03:00 PM",
    "04:00 PM", "05:00 PM", "06:00 PM", "07:00 PM",
]

RULETAS = ["granjita", "lotto_activo", "lotto_rey", "selva_plus"]


def slot_vacio() -> dict:
    return {"code": None, "name": None}


def estructura_base(fecha_str: str, ahora_str: str) -> dict:
    return {
        "date": fecha_str,
        "timezone": "UTC-4",
        "roulettes": {
            ruleta: {hora: slot_vacio() for hora in HORARIOS}
            for ruleta in RULETAS
        },
        "last_run_ve": ahora_str,
    }


def normalizar_hora(hora_raw: str) -> str | None:
    limpia = re.sub(r"\s+", " ", hora_raw.strip().upper())
    m = re.match(r"^(\d{1,2}):(\d{2})(?:\s*(AM|PM))?$", limpia)
    if not m:
        return None
    h = int(m.group(1))
    minuto = m.group(2)
    ampm = m.group(3)

    if minuto != "00":
        return None

    if ampm is None:
        if 8 <= h <= 11:
            ampm = "AM"
        elif h == 12 or 1 <= h <= 7:
            ampm = "PM"
        else:
            return None

    candidato = f"{h:02d}:00 {ampm}"
    return candidato if candidato in HORARIOS else None


def obtener_html(url: str) -> str | None:
    req = Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "es-VE,es;q=0.9,en;q=0.8",
        },
    )
    try:
        with urlopen(req, timeout=20) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except (HTTPError, URLError, TimeoutError) as exc:
        print(f"Aviso al consultar {url}: {exc}")
        return None


def extraer_resultados_html(html: str) -> dict[str, dict]:
    texto = re.sub(r"<script.*?</script>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    texto = re.sub(r"<style.*?</style>", " ", texto, flags=re.DOTALL | re.IGNORECASE)
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = unescape(texto)
    texto = re.sub(r"\s+", " ", texto).strip()

    patron = re.compile(
        r"\b(\d{1,2}:\d{2}(?:\s*(?:AM|PM|am|pm))?)\b\s*[:\-]?\s*(\d{1,2}|00)\s+([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)"
    )

    encontrados: dict[str, dict] = {}
    for hora_raw, codigo_raw, nombre_raw in patron.findall(texto):
        hora_key = normalizar_hora(hora_raw)
        if not hora_key:
            continue
        code_norm = "00" if codigo_raw == "00" else codigo_raw.zfill(2)
        name_norm = nombre_raw.strip().capitalize()
        encontrados[hora_key] = {
            "code": code_norm,
            "name": name_norm,
        }

    return encontrados


def main() -> None:
    ve_dt = datetime.now(timezone(timedelta(hours=-4)))
    ve_now = ve_dt.strftime("%Y-%m-%d %H:%M:%S")
    fecha_hoy = ve_dt.strftime("%Y-%m-%d")

    try:
        with open("resultados.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = estructura_base(fecha_hoy, ve_now)

    if not isinstance(data, dict):
        data = estructura_base(fecha_hoy, ve_now)

    base = estructura_base(fecha_hoy, ve_now)

    es_mismo_dia = data.get("date") == fecha_hoy
    roulettes_prev = (
        data.get("roulettes", {})
        if es_mismo_dia and isinstance(data.get("roulettes"), dict)
        else {}
    )

    for ruleta in RULETAS:
        prev_slots = roulettes_prev.get(ruleta, {}) if isinstance(roulettes_prev.get(ruleta), dict) else {}
        for hora in HORARIOS:
            prev_item = prev_slots.get(hora, {})
            if isinstance(prev_item, dict):
                base["roulettes"][ruleta][hora] = {
                    "code": prev_item.get("code"),
                    "name": prev_item.get("name"),
                }

    for ruleta, url in FUENTES.items():
        html = obtener_html(url)
        detectados = extraer_resultados_html(html) if html else {}
        for hora, sorteo in detectados.items():
            actual_slot = base["roulettes"][ruleta][hora]
            if actual_slot["code"] is None or actual_slot["name"] is None or actual_slot != sorteo:
                base["roulettes"][ruleta][hora] = sorteo
        print(f"{ruleta}: {len(detectados)} horarios detectados en HTML.")

    with open("resultados.json", "w", encoding="utf-8") as f:
        json.dump(base, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
