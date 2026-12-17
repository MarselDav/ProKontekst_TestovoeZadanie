"""1. Подготовка и загрузка всех частей лога визитов за июль 2026 года."""
import os
import time
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

SOURCE = "cross_device_last_significantTrafficSource"
FIELDS = ["visitID", "clientID", "date", "startURL", SOURCE,
          "purchaseID", "purchaseRevenue", "purchaseCurrency",
          "purchasedProductPurchaseID", "purchasedProductID",
          "purchasedProductBrand", "purchasedProductPrice", "purchasedProductQuantity"]
PARAMS = dict(date1="2026-07-01", date2="2026-07-31", source="visits",
              fields=",".join("ym:s:" + field for field in FIELDS))


def download(counter, token, folder="raw", wait=3600, session=None):
    if not str(counter).isdigit() or not token:
        raise ValueError("Нужны числовой ID счётчика и OAuth-токен")
    base = f"https://api-metrika.yandex.net/management/v1/counter/{counter}"
    if session is None:
        session = requests.Session()
        # Повторяем чтение при временных ошибках. Повтор POST может создать второй лог.
        retries = Retry(total=4, backoff_factor=2, allowed_methods={"GET"},
                        status_forcelist=[429, 500, 502, 503, 504])
        session.mount("https://", HTTPAdapter(max_retries=retries))
    session.headers.update(Authorization=f"OAuth {token}")

    def call(method, path, **kwargs):
        response = session.request(method, base + path, timeout=(10, 120), **kwargs)
        response.raise_for_status()
        return response

    estimate = call("GET", "/logrequests/evaluate", params=PARAMS).json()["log_request_evaluation"]
    if not estimate["possible"]:
        raise RuntimeError(f"Недостаточно квоты. Разбейте июль на интервалы. Оценка {estimate}")
    job = call("POST", "/logrequests", params=PARAMS).json()["log_request"]
    rid = job["request_id"]
    path = f"/logrequest/{rid}"
    print("Номер запроса", rid, flush=True)
    deadline = time.monotonic() + wait
    while True:
        job = call("GET", path).json()["log_request"]
        if job["status"] == "processed":
            break
        if job["status"] not in ("created", "processing"):
            raise RuntimeError(f"Запрос {rid} завершён со статусом {job['status']}")
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Проверьте состояние запроса {rid} перед повторным запуском")
        time.sleep(15)

    parts = sorted(int(p["part_number"]) for p in job["parts"])
    if not parts or len(set(parts)) != len(parts):
        raise ValueError("Пустой или некорректный список частей")
    out = Path(folder) / str(rid)
    out.mkdir(parents=True, exist_ok=True)
    # Сначала сохраняем все части, не публикуем незавершённую выгрузку.
    for number in parts:
        tmp = out / f"part_{number:05}.tmp"
        with call("GET", f"{path}/part/{number}/download", stream=True) as response:
            with tmp.open("wb") as f:
                for block in response.iter_content(1024 * 1024):
                    f.write(block)
        if not tmp.stat().st_size:
            raise IOError(f"Пустая часть {number}")
        tmp.replace(tmp.with_suffix(".tsv"))
    (out / "READY").write_text(str(len(parts)), encoding="utf-8")
    print("Сохранено в", out)
    # Освобождаем квоту только после успешной записи файлов.
    call("POST", path + "/clean")
    return out


if __name__ == "__main__":
    download(os.environ["METRIKA_COUNTER_ID"], os.environ["METRIKA_TOKEN"])

