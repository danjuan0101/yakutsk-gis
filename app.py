import os, math, json, re, requests
from flask import Flask, request, jsonify, send_from_directory

app = Flask(__name__, static_folder="static")
FOLDER_ID = os.getenv("YC_FOLDER_ID", "")
IAM_TOKEN = os.getenv("YC_IAM_TOKEN", "")   # или YC_API_KEY
API_KEY = os.getenv("YC_API_KEY", "")
URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"
MAX_OBJECTS = 20

def dist(a, b):  # гаверсинус, метры
    R = 6371000
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dp, dl = p2 - p1, math.radians(b["lng"] - a["lng"])
    h = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * R * math.asin(math.sqrt(h))

@app.get("/")
def index(): return send_from_directory("static", "index.html")

@app.get("/data.json")
def data(): return send_from_directory(".", "data.json")

@app.post("/api/ask")
def ask():
    body = request.get_json(silent=True) or {}
    question = (body.get("question") or "").strip()
    objects = body.get("context") or []
    sel = body.get("selectedObject")
    if not question:
        return jsonify(error="Пустой вопрос"), 400
    if not (FOLDER_ID and (IAM_TOKEN or API_KEY)):
        return jsonify(error="На сервере не заданы YC_FOLDER_ID и YC_IAM_TOKEN/YC_API_KEY"), 500

    # ограничиваем контекст: ближайшие к выбранному объекту (иначе — к центру)
    ref = sel or {"lat": 62.0355, "lng": 129.6755}
    ctx = []
    for o in objects:
        ctx.append({"id": o["id"], "name": o["name"], "type": o["type"], "address": o.get("address", ""),
                    "lat": o["lat"], "lng": o["lng"], "distance_m": round(dist(ref, o))})
    ctx.sort(key=lambda o: o["distance_m"])
    ctx = ctx[:MAX_OBJECTS]

    sel_txt = (f"Выбранный объект: {sel['name']} (id {sel['id']}, тип {sel['type']}). "
               "Поле distance_m — расстояние от него в метрах.\n") if sel else \
              "Объект не выбран; distance_m считается от центра города.\n"
    prompt = (f"Ниже — список объектов инфраструктуры Якутска в формате JSON. Ответь на вопрос, "
              f"используя только эти данные. Если ответа нет в данных, скажи об этом.\n{sel_txt}"
              f"В последней строке напиши «ОБЪЕКТЫ: id1,id2» — id упомянутых объектов (или «ОБЪЕКТЫ: нет»).\n"
              f"Вопрос: {question}\nДанные: {json.dumps(ctx, ensure_ascii=False)}")
    headers = {"Authorization": f"Api-Key {API_KEY}" if API_KEY else f"Bearer {IAM_TOKEN}",
               "x-folder-id": FOLDER_ID}
    payload = {"modelUri": f"gpt://{FOLDER_ID}/yandexgpt-lite",
               "completionOptions": {"stream": False, "temperature": 0.3, "maxTokens": "500"},
               "messages": [{"role": "system", "text": "Ты — ГИС-ассистент. Отвечай кратко, используя только предоставленные данные."},
                            {"role": "user", "text": prompt}]}
    try:
        r = requests.post(URL, headers=headers, json=payload, timeout=30)
    except requests.Timeout:
        return jsonify(error="Таймаут: YandexGPT не ответил за 30 секунд. Повторите запрос."), 504
    except requests.RequestException:
        return jsonify(error="Сетевая ошибка при обращении к YandexGPT."), 502
    if r.status_code in (401, 403):
        return jsonify(error="Неверный или просроченный токен (IAM-токен живёт 12 часов)."), 401
    if r.status_code == 429:
        return jsonify(error="Превышен лимит запросов к YandexGPT. Попробуйте позже."), 429
    if r.status_code != 200:
        return jsonify(error=f"Ошибка YandexGPT ({r.status_code}): {r.text[:200]}"), 502

    text = r.json()["result"]["alternatives"][0]["message"]["text"]
    ids = []
    m = re.search(r"ОБЪЕКТЫ:\s*([\d,\s]+)", text)
    if m: ids = [int(x) for x in re.findall(r"\d+", m.group(1))]
    answer = re.sub(r"\n?\s*ОБЪЕКТЫ:.*$", "", text, flags=re.S).strip()
    return jsonify(answer=answer, highlight=ids)

if __name__ == "__main__":
    app.run(debug=True, port=5000)
