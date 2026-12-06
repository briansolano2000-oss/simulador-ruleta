import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URL_RESULTADOS = "https://loteriadehoy.com/animalitos/resultados/"

HORARIOS = [
    "08:00 AM", "09:00 AM", "10:00 AM", "11:00 AM",
    "12:00 PM", "01:00 PM", "02:00 PM", "03:00 PM",
    "04:00 PM", "05:00 PM", "06:00 PM", "07:00 PM",
]

RULETAS = [
    "granjita",
    "lotto_activo",
    "guacharo_activo",
    "el_guacharito_millonario",
    "selva_plus",
]

SECCIONES_RULETA = [
    ("lotto_activo", "Resultados Lotto Activo el dia"),
    ("granjita", "Resultados La Granjita el dia"),
    ("guacharo_activo", "Resultados Guacharo Activo el dia"),
    ("el_guacharito_millonario", "Resultados El Guacharito Millonario el dia"),
    ("selva_plus", "Resultados Selva Plus el dia"),
]

MARCADORES_FIN_SECCION = [
    "Resultados Lotto Activo el dia",
    "Resultados La Granjita el dia",
    "Resultados Lotto Activo 2",
    "Resultados Guacharo Activo el dia",
    "Resultados El Guacharito Millonario el dia",
    "Resultados Selva Plus el dia",
    "Resultados Centena Plus el dia",
    "Resultados Lotto Activo Int",
    "Resultados Mega Animal 40 el dia",
    "Resultados Centena Animalitos el dia",
    "Resultados Chance Con Animalitos el dia",
    "Resultados Ruleta Activa el dia",
    "Resultados Granja Millionaria el dia",
    "Resultados La-Ricachona el dia",
    "Resultados Jungla Millonaria el dia",
    "Resultados Loto Chaima el dia",
]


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


def normalizar_busqueda(texto: str) -> str:
    sin_tildes = "".join(
        ch for ch in unicodedata.normalize("NFD", texto)
        if unicodedata.category(ch) != "Mn"
    )
    return re.sub(r"[ \t]+", " ", sin_tildes).strip().lower()


def normalizar_hora_a_franja(
    hora_raw: str,
    permitir_cuarto_hora: bool = False,
    ajustar_adelanto_30m: bool = False,
) -> str | None:
    limpia = re.sub(r"\s+", " ", hora_raw.strip().upper())
    m = re.match(r"^(\d{1,2}):(\d{2})\s*(AM|PM)$", limpia)
    if not m:
        return None
    h = int(m.group(1))
    minuto = m.group(2)
    ampm = m.group(3)

    if minuto == "00":
        franja = f"{h:02d}:00 {ampm}"
    elif ajustar_adelanto_30m and minuto == "30":
        franja = f"{h:02d}:00 {ampm}"
    elif permitir_cuarto_hora and minuto == "15":
        franja = f"{h:02d}:00 {ampm}"
    else:
        franja = f"{h:02d}:00 {ampm}"

    return franja if franja in HORARIOS else None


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


def extraer_bloque_seccion(texto: str, marcador_inicio: str) -> str:
    texto_busqueda = normalizar_busqueda(texto)
    inicio_busqueda = normalizar_busqueda(marcador_inicio)
    idx = texto_busqueda.find(inicio_busqueda)
    if idx == -1:
        return ""
    inicio_datos = idx + len(inicio_busqueda)
    fin = len(texto_busqueda)
    for marcador in MARCADORES_FIN_SECCION:
        marcador_limpio = normalizar_busqueda(marcador)
        pos = texto_busqueda.find(marcador_limpio, inicio_datos)
        if pos != -1 and pos < fin:
            fin = pos
    return texto_busqueda[inicio_datos:fin]


def parsear_sorteos_bloque(
    bloque: str,
    permitir_cuarto_hora: bool = False,
    ajustar_adelanto_30m: bool = False,
) -> dict[str, dict]:
    # Une líneas cercanas con espacio para no perder "20 Cochino" si la hora está en la línea siguiente
    bloque_plano = re.sub(r"\s+", " ", bloque).strip()

    patron_a = re.compile(
        r"\b(00|\d{1,2})\s+([a-zñ]+(?:\s+[a-zñ]+){0,3})\s*(?:[-–:]|\s+).*?(\d{1,2}:\d{2}\s*(?:am|pm))",
        re.IGNORECASE,
    )
    patron_b = re.compile(
        r"(\d{1,2}:\d{2}\s*(?:am|pm))\s*(?:[-–:]|\s+).*?\b(00|\d{1,2})\s+([a-zñ]+(?:\s+[a-zñ]+){0,3})",
        re.IGNORECASE,
    )

    encontrados: dict[str, dict] = {}

    # Busca de forma acotada dentro de cada mención de hora para no saltar de un sorteo a otro
    for match_hora in re.finditer(r"\b(\d{1,2}:\d{2}\s*(?:am|pm))\b", bloque_plano, re.IGNORECASE):
        hora_raw = match_hora.group(1)
        franja = normalizar_hora_a_franja(
            hora_raw,
            permitir_cuarto_hora=permitir_cuarto_hora,
            ajustar_adelanto_30m=ajustar_adelanto_30m,
        )
        if not franja:
            continue

        ini = max(0, match_hora.start() - 45)
        fin = min(len(bloque_plano), match_hora.end() + 45)
        ventana = bloque_plano[ini:fin]

        m_antes = re.search(
            r"\b(00|\d{1,2})\s+([a-zñ]+(?:\s+[a-zñ]+){0,3})\s*[-–:]?\s*$",
            bloque_plano[ini:match_hora.start()],
            re.IGNORECASE,
        )
        m_despues = re.search(
            r"^\s*[-–:]?\s*\b(00|\d{1,2})\s+([a-zñ]+(?:\s+[a-zñ]+){0,3})",
            bloque_plano[match_hora.end():fin],
            re.IGNORECASE,
        )

        elegido = m_antes or m_despues
        if elegido:
            codigo_raw = elegido.group(1)
            nombre_raw = elegido.group(2)
            code_norm = "00" if codigo_raw == "00" else codigo_raw.zfill(2)
            name_norm = re.sub(r"\s+", " ", nombre_raw.strip()).title()
            encontrados[franja] = {"code": code_norm, "name": name_norm}

    # Respaldo con patrones amplios si alguna franja aún no se capturó
    for codigo_raw, nombre_raw, hora_raw in patron_a.findall(bloque_plano):
        franja = normalizar_hora_a_franja(
            hora_raw,
            permitir_cuarto_hora=permitir_cuarto_hora,
            ajustar_adelanto_30m=ajustar_adelanto_30m,
        )
        if franja and franja not in encontrados:
            code_norm = "00" if codigo_raw == "00" else codigo_raw.zfill(2)
            name_norm = re.sub(r"\s+", " ", nombre_raw.strip()).title()
            encontrados[franja] = {"code": code_norm, "name": name_norm}

    for hora_raw, codigo_raw, nombre_raw in patron_b.findall(bloque_plano):
        franja = normalizar_hora_a_franja(
            hora_raw,
            permitir_cuarto_hora=permitir_cuarto_hora,
            ajustar_adelanto_30m=ajustar_adelanto_30m,
        )
        if franja and franja not in encontrados:
            code_norm = "00" if codigo_raw == "00" else codigo_raw.zfill(2)
            name_norm = re.sub(r"\s+", " ", nombre_raw.strip()).title()
            encontrados[franja] = {"code": code_norm, "name": name_norm}

    return encontrados


def extraer_sorteos_por_ruleta(html: str) -> dict[str, dict[str, dict]]:
    texto = re.sub(r"<script.*?</script>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    texto = re.sub(r"<style.*?</style>", " ", texto, flags=re.DOTALL | re.IGNORECASE)
    texto = re.sub(r"</?(?:p|div|tr|td|th|li|ul|ol|h[1-6]|section|article|br)\b[^>]*>", "\n", texto, flags=re.IGNORECASE)
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = unescape(texto)
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n\s*\n+", "\n", texto).strip()

    resultados: dict[str, dict[str, dict]] = {r: {} for r in RULETAS}
    for ruleta, marcador in SECCIONES_RULETA:
        bloque = extraer_bloque_seccion(texto, marcador)
        permitir_15 = ruleta == "selva_plus"
        adelanto_30 = ruleta == "el_guacharito_millonario"
        resultados[ruleta] = parsear_sorteos_bloque(
            bloque,
            permitir_cuarto_hora=permitir_15,
            ajustar_adelanto_30m=adelanto_30,
        )

    return resultados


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

    html = obtener_html(URL_RESULTADOS)
    detectados_por_ruleta = extraer_sorteos_por_ruleta(html) if html else {r: {} for r in RULETAS}
    for r, m in SECCIONES_RULETA:
        b = extraer_bloque_seccion(
            re.sub(
                r"\s+",
                " ",
                re.sub(r"<[^>]+>", " ", unescape(html or "")),
            ),
            m,
        
        for r, m in SECCIONES_RULETA:
        b = extraer_bloque_seccion(
            re.sub(
                r"\s+",
                " ",
                re.sub(r"<[^>]+>", " ", unescape(html or "")),
            ),
            m,
        )
        print(f"[DEBUG] {r}: largo_bloque={len(b)} | tiene_02pm={'02:00 pm' in b}")
        
    total_detectados = 0
    for ruleta in RULETAS:
        hallazgos = detectados_por_ruleta.get(ruleta, {})
        total_detectados += len(hallazgos)
        for hora, sorteo in hallazgos.items():
            actual_slot = base["roulettes"][ruleta][hora]
            if actual_slot["code"] is None or actual_slot["name"] is None or actual_slot != sorteo:
                base["roulettes"][ruleta][hora] = sorteo
        print(f"{ruleta}: {len(hallazgos)} horarios detectados -> {sorted(hallazgos.keys())}")

    print(f"Total horarios detectados en {URL_RESULTADOS}: {total_detectados}")

    with open("resultados.json", "w", encoding="utf-8") as f:
        json.dump(base, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
