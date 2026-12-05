import json
import re
from datetime import datetime, timezone, timedelta
from html import unescape
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URL_LOTTO_ACTIVO = "https://www.lottoactivo.com/resultados/animalitos/"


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


def extraer_sorteos_lotto_activo(html: str) -> list[dict]:
    # Limpia etiquetas HTML y busca pares de hora + numero/animal en el texto visible
    texto = re.sub(r"<script.*?</script>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    texto = re.sub(r"<style.*?</style>", " ", texto, flags=re.DOTALL | re.IGNORECASE)
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = unescape(texto)
    texto = re.sub(r"\s+", " ", texto).strip()

    # Busca patrones como "09:00 AM ... 00 Ballena" o "09:00 ... 24 Iguana"
    patron = re.compile(
        r"\b(\d{1,2}:\d{2}(?:\s*(?:AM|PM|am|pm))?)\b\s*[:\-]?\s*(\d{1,2}|00)\s+([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)"
    )

    sorteos = []
    vistos = set()
    for hora, codigo, animal in patron.findall(texto):
        codigo_norm = "00" if codigo == "00" else codigo.zfill(2)
        animal_norm = animal.strip().capitalize()
        clave = (hora.strip(), codigo_norm, animal_norm)
        if clave not in vistos:
            vistos.add(clave)
            sorteos.append({
                "hora": hora.strip(),
                "codigo": codigo_norm,
                "animal": animal_norm,
            })

    return sorteos


def main() -> None:
    ve_dt = datetime.now(timezone(timedelta(hours=-4)))
    ve_now = ve_dt.strftime("%Y-%m-%d %H:%M:%S")
    fecha_hoy = ve_dt.strftime("%Y-%m-%d")

    try:
        with open("resultados.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}

    if not isinstance(data, dict):
        data = {}

    data["last_run_ve"] = ve_now
    data["fecha_sorteo"] = fecha_hoy
    data.setdefault("ruletas", {})
    data["ruletas"].setdefault("lotto_activo", {
        "nombre": "Lotto Activo",
        "ultimo": None,
        "historial": [],
    })

    html = obtener_html(URL_LOTTO_ACTIVO)
    sorteos_detectados = extraer_sorteos_lotto_activo(html) if html else []

    bloque_la = data["ruletas"]["lotto_activo"]
    bloque_la["nombre"] = "Lotto Activo"

    if sorteos_detectados:
        bloque_la["ultimo"] = sorteos_detectados[-1]
        bloque_la["historial"] = sorteos_detectados
        print(f"Lotto Activo actualizado: {len(sorteos_detectados)} sorteos encontrados.")
    else:
        print("No se detectaron sorteos nuevos desde el HTML; se conservan los datos actuales.")

    with open("resultados.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
