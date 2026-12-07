import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URL_RESULTADOS = "https://loteriadehoy.com/animalitos/resultados/"

HORARIOS_00 = [
    "08:00 AM", "09:00 AM", "10:00 AM", "11:00 AM",
    "12:00 PM", "01:00 PM", "02:00 PM", "03:00 PM",
    "04:00 PM", "05:00 PM", "06:00 PM", "07:00 PM",
]

HORARIOS_30 = [
    "08:30 AM", "09:30 AM", "10:30 AM", "11:30 AM",
    "12:30 PM", "01:30 PM", "02:30 PM", "03:30 PM",
    "04:30 PM", "05:30 PM", "06:30 PM", "07:30 PM",
]

HORARIOS_15 = [
    "08:15 AM", "09:15 AM", "10:15 AM", "11:15 AM",
    "12:15 PM", "01:15 PM", "02:15 PM", "03:15 PM",
    "04:15 PM", "05:15 PM", "06:15 PM", "07:15 PM",
    "08:15 PM",
]

HORARIOS_POR_RULETA = {
    "granjita": HORARIOS_00,
    "lotto_activo": HORARIOS_00,
    "guacharo_activo": HORARIOS_00,
    "el_guacharito_millonario": HORARIOS_30,
    "selva_plus": HORARIOS_15,
}

RULETAS = list(HORARIOS_POR_RULETA.keys())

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

MESES_ES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
    "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}

CATALOGO_ANIMALITOS = {
    "0": "Delfin",
    "00": "Ballena",
    "01": "Carnero", "02": "Toro", "03": "Ciempies", "04": "Alacran",
    "05": "Leon", "06": "Rana", "07": "Perico", "08": "Raton",
    "09": "Aguila", "10": "Tigre", "11": "Gato", "12": "Caballo",
    "13": "Mono", "14": "Paloma", "15": "Zorro", "16": "Oso",
    "17": "Pavo", "18": "Burro", "19": "Chivo", "20": "Cochino",
    "21": "Gallo", "22": "Camello", "23": "Cebra", "24": "Iguana",
    "25": "Gallina", "26": "Vaca", "27": "Perro", "28": "Zamuro",
    "29": "Elefante", "30": "Caiman", "31": "Lapa", "32": "Ardilla",
    "33": "Pescado", "34": "Venado", "35": "Jirafa", "36": "Culebra",
    "A": "Leoncito",
    "B": "Selva Plus",
}


def slot_vacio() -> dict:
    return {"code": None, "name": None}


def estructura_base(fecha_str: str, ahora_str: str) -> dict:
    return {
        "date": fecha_str,
        "timezone": "UTC-4",
        "roulettes": {
            ruleta: {hora: slot_vacio() for hora in HORARIOS_POR_RULETA[ruleta]}
            for ruleta in RULETAS
        },
        "last_run_ve": ahora_str,
    }


def normalizar_busqueda(texto: str) -> str:
    sin_tildes = "".join(
        ch for ch in unicodedata.normalize("NFD", texto)
        if unicodedata.category(ch) != "Mn"
    )
    return re.sub(r"\s+", " ", sin_tildes).strip().lower()


def hora_str_a_minutos(hora_raw: str) -> int | None:
    limpia = re.sub(r"\s+", " ", hora_raw.strip().upper())
    m = re.match(r"^(\d{1,2}):(\d{2})\s*(AM|PM)$", limpia)
    if not m:
        return None
    h = int(m.group(1)) % 12
    minuto = int(m.group(2))
    if m.group(3) == "PM":
        h += 12
    return h * 60 + minuto


def normalizar_hora_a_franja(hora_raw: str, ruleta: str) -> str | None:
    limpia = re.sub(r"\s+", " ", hora_raw.strip().upper())
    m = re.match(r"^(\d{1,2}):(\d{2})\s*(AM|PM)$", limpia)
    if not m:
        return None
    h = int(m.group(1))
    minuto = m.group(2)
    ampm = m.group(3)
    validas = HORARIOS_POR_RULETA.get(ruleta, HORARIOS_00)

    exacta = f"{h:02d}:{minuto} {ampm}"
    if exacta in validas:
        return exacta

    for candidata in validas:
        cm = re.match(r"^(\d{2}):(\d{2})\s*(AM|PM)$", candidata)
        if cm and int(cm.group(1)) == h and cm.group(3) == ampm:
            return candidata

    return None


def normalizar_codigo(codigo_raw: str, nombre_raw: str = "") -> str | None:
    limpio = codigo_raw.strip().upper()
    nombre_limpio = normalizar_busqueda(nombre_raw)

    if limpio in {"A", "B"}:
        return limpio
    if limpio == "00":
        return "00"
    if limpio == "0":
        if "ballena" in nombre_limpio:
            return "00"
        return "0"
    if limpio.isdigit():
        num = int(limpio)
        if 1 <= num <= 100:
            return f"{num:02d}" if num < 100 else "100"
    return None


def extraer_fecha_bloque(bloque: str) -> str | None:
    m = re.search(
        r"\b(\d{1,2})\s+de\s+([a-zñ]+)\s+de\s+(\d{4})\b",
        bloque,
        flags=re.IGNORECASE,
    )
    if not m:
        return None
    dia = int(m.group(1))
    mes_nombre = normalizar_busqueda(m.group(2))
    anio = int(m.group(3))
    mes = MESES_ES.get(mes_nombre)
    if not mes:
        return None
    try:
        return datetime(anio, mes, dia).strftime("%Y-%m-%d")
    except ValueError:
        return None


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


def extraer_bloque_seccion(texto_plano_norm: str, marcador_inicio: str) -> str:
    inicio_busqueda = normalizar_busqueda(marcador_inicio)
    idx = texto_plano_norm.find(inicio_busqueda)
    if idx == -1:
        return ""

    inicio_datos = idx + len(inicio_busqueda)
    fin = len(texto_plano_norm)

    for marcador in MARCADORES_FIN_SECCION:
        marcador_limpio = normalizar_busqueda(marcador)
        if marcador_limpio == inicio_busqueda:
            continue
        pos = texto_plano_norm.find(marcador_limpio, inicio_datos)
        if pos != -1 and pos < fin:
            fin = pos

    return texto_plano_norm[inicio_datos:fin].strip()


def parsear_sorteos_bloque(
    bloque: str,
    ruleta: str,
    fecha_hoy: str,
    minutos_actuales_ve: int,
) -> dict[str, dict]:
    if not bloque:
        return {}

    fecha_bloque = extraer_fecha_bloque(bloque)
    if fecha_bloque and fecha_bloque != fecha_hoy:
        print(f"Bloque descartado por fecha distinta ({fecha_bloque} != {fecha_hoy})")
        return {}

    bloque_limpio = re.sub(
        r"^\s*\d{1,2}\s+de\s+[a-zñ]+\s+de\s+\d{4}\s*\.?\s*",
        "",
        bloque,
        flags=re.IGNORECASE,
    )

    patron = re.compile(
        r"\b(00|\d{1,3}|[ab])\s+([a-zñ\-]+(?:\s+[a-zñ\-]+){0,4}?)\s+(\d{1,2}:\d{2}\s*(?:am|pm))\b",
        re.IGNORECASE,
    )

    encontrados: dict[str, dict] = {}
    for codigo_raw, nombre_raw, hora_raw in patron.findall(bloque_limpio):
        mins_sorteo = hora_str_a_minutos(hora_raw)
        if mins_sorteo is None or mins_sorteo > (minutos_actuales_ve + 15):
            continue

        franja = normalizar_hora_a_franja(hora_raw, ruleta=ruleta)
        code_norm = normalizar_codigo(codigo_raw, nombre_raw)
        if not franja or not code_norm:
            continue

        name_norm = re.sub(r"\s+", " ", nombre_raw.strip()).title()
        if not name_norm:
            name_norm = CATALOGO_ANIMALITOS.get(code_norm, "Animalito")

        encontrados[franja] = {"code": code_norm, "name": name_norm}

    return encontrados


def extraer_sorteos_por_ruleta(
    html: str,
    fecha_hoy: str,
    minutos_actuales_ve: int,
) -> dict[str, dict[str, dict]]:
    texto = re.sub(r"<script.*?</script>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    texto = re.sub(r"<style.*?</style>", " ", texto, flags=re.DOTALL | re.IGNORECASE)
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = unescape(texto)
    texto_norm = normalizar_busqueda(texto)

    resultados: dict[str, dict[str, dict]] = {r: {} for r in RULETAS}
    for ruleta, marcador in SECCIONES_RULETA:
        bloque = extraer_bloque_seccion(texto_norm, marcador)
        hallazgos = parsear_sorteos_bloque(
            bloque,
            ruleta=ruleta,
            fecha_hoy=fecha_hoy,
            minutos_actuales_ve=minutos_actuales_ve,
        )
        resultados[ruleta] = hallazgos
        if not hallazgos:
            muestra = bloque[:180] if bloque else "[BLOQUE VACIO - NO ENCONTRO EL MARCADOR]"
            print(f"[DEBUG {ruleta}] len={len(bloque)} | muestra={muestra}")

    return resultados


def main() -> None:
    ve_dt = datetime.now(timezone(timedelta(hours=-4)))
    ve_now = ve_dt.strftime("%Y-%m-%d %H:%M:%S")
    fecha_hoy = ve_dt.strftime("%Y-%m-%d")
    minutos_actuales_ve = ve_dt.hour * 60 + ve_dt.minute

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
        for hora in HORARIOS_POR_RULETA[ruleta]:
            prev_item = prev_slots.get(hora, {})
            if isinstance(prev_item, dict) and prev_item.get("code") is not None:
                mins_slot = hora_str_a_minutos(hora)
                if mins_slot is not None and mins_slot <= (minutos_actuales_ve + 15):
                    prev_code = normalizar_codigo(str(prev_item.get("code")), str(prev_item.get("name") or ""))
                    base["roulettes"][ruleta][hora] = {
                        "code": prev_code or str(prev_item.get("code")),
                        "name": prev_item.get("name"),
                    }

    html = obtener_html(URL_RESULTADOS)
    detectados_por_ruleta = (
        extraer_sorteos_por_ruleta(html, fecha_hoy, minutos_actuales_ve)
        if html
        else {r: {} for r in RULETAS}
    )

    total_detectados = 0
    for ruleta in RULETAS:
        hallazgos = detectados_por_ruleta.get(ruleta, {})
        total_detectados += len(hallazgos)
        for hora, sorteo in hallazgos.items():
            base["roulettes"][ruleta][hora] = sorteo
        print(f"{ruleta}: {len(hallazgos)} horarios detectados -> {sorted(hallazgos.keys())}")

    print(f"Total horarios detectados en {URL_RESULTADOS}: {total_detectados}")

    with open("resultados.json", "w", encoding="utf-8") as f:
        json.dump(base, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
