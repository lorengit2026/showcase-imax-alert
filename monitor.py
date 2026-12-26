
import json
import os
import urllib.request
from pathlib import Path

API_URL = "https://api.voyalcine.net/films/6079/tree/showcase"
STATE_FILE = Path("state.json")

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]


def get_json(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def get_imax_schedule(data):
    schedule = {}

    for date, cinemas in data.get("days", {}).items():
        for cinema in cinemas:
            if cinema.get("id") != 18:
                continue

            for fmt in cinema.get("formats", []):
                if fmt.get("formatDescription") != "IMAX-Subtitulado":
                    continue

                performances = []

                for performance in fmt.get("performances", []):
                    performances.append({
                        "id": str(performance["performanceId"]),
                        "time": performance["showTime"]
                    })

                if performances:
                    schedule[date] = performances

    if not schedule:
        raise RuntimeError(
            "No se encontraron funciones IMAX. "
            "No se actualizará el estado."
        )

    return schedule


def send_telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    payload = {
        "chat_id": CHAT_ID,
        "text": message
    }

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))

    if not result.get("ok"):
        raise RuntimeError("Telegram no confirmó el envío.")


# 1. Consultar Showcase
data = get_json(API_URL)

if data.get("id") != 6079:
    raise RuntimeError("La API devolvió una película inesperada.")

current = get_imax_schedule(data)

# 2. Cargar memoria anterior
if STATE_FILE.exists():
    with STATE_FILE.open("r", encoding="utf-8") as file:
        state = json.load(file)

    first_run = False
else:
    state = {
        "seen_dates": [],
        "seen_performance_ids": {}
    }
    first_run = True

known_dates = set(state["seen_dates"])
known_performances = state["seen_performance_ids"]

# 3. Detectar incorporaciones
new_dates = [] if first_run else sorted(set(current) - known_dates)
new_performances = {}

if not first_run:
    for date, performances in current.items():
        if date in known_dates:
            old_ids = set(known_performances.get(date, []))

            additions = [
                p for p in performances
                if p["id"] not in old_ids
            ]

            if additions:
                new_performances[date] = additions

# 4. Preparar notificación
messages = []

if new_dates:
    messages.append("🆕 NUEVAS FECHAS IMAX")

    for date in new_dates:
        times = sorted(p["time"] for p in current[date])
        messages.append(
            display_date = "-".join(reversed(date.split("-")))
            f"\n📅 {display_date}\nHorarios: {', '.join(times)}"
        )

if new_performances:
    messages.append("\n🎬 NUEVAS FUNCIONES IMAX")

    for date, performances in sorted(new_performances.items()):
        times = sorted(p["time"] for p in performances)
        messages.append(
            display_date = "-".join(reversed(date.split("-")))
            f"\n📅 {display_date}\nNuevos horarios: {', '.join(times)}"
        )

if messages:
    upcoming = []

    for date, performances in sorted(current.items()):
        for performance in performances:
            upcoming.append((date, performance["time"]))

    messages.append("\n\n🍿 FUNCIONES PUBLICADAS")
    for date, time in upcoming[:5]:
        display_date = "-".join(reversed(date.split("-")))
        messages.append(f"• {display_date} — {time}")

    messages.append(
        "\nFuente: Showcase IMAX Norcenter\n"
        "Película: Duna: Parte Tres"
    )

    send_telegram("\n".join(messages))
    print("Novedades enviadas a Telegram.")
else:
    print("Sin novedades. No se envió ningún mensaje.")

# 5. Actualizar memoria acumulativa
# No eliminamos fechas ni funciones que hayan desaparecido.
state["seen_dates"] = sorted(
    known_dates | set(current)
)

for date, performances in current.items():
    old_ids = set(known_performances.get(date, []))
    current_ids = {p["id"] for p in performances}

    known_performances[date] = sorted(old_ids | current_ids)

state["seen_performance_ids"] = known_performances

with STATE_FILE.open("w", encoding="utf-8") as file:
    json.dump(state, file, indent=2, ensure_ascii=False)

print("Estado actualizado correctamente.")
