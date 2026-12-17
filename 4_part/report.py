"""2. Подготовка отчёта из CSV или каталога с частями TSV."""
import argparse
import ast
import csv
import math
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
from download import SOURCE
from workbook import save

START, END = "2026-07-01", "2026-07-31"
DAYS = pd.date_range(START, END)
ORDERS = ["purchaseID", "purchaseRevenue"]
ITEMS = ["purchasedProductPurchaseID", "purchasedProductBrand",
         "purchasedProductPrice", "purchasedProductQuantity"]


def array(value):
    if value in ("", "[]", "NULL", r"\N"):
        return []
    values = ast.literal_eval(value)
    if not isinstance(values, list):
        raise ValueError(f"Ожидался массив, получено {str(value)[:50]}")
    return values


def read_data(path, reference=False):
    if path.is_dir():
        files = sorted(path.glob("*.tsv"))
        if not (path / "READY").exists() or int((path / "READY").read_text()) != len(files):
            raise ValueError("Выгрузка ещё не завершена")
    else:
        files = [path]
    frames = []
    for f in files:
        with f.open(encoding="utf-8-sig") as handle:
            header = handle.readline()
        sep = max(["\t", ";", ","], key=header.count)
        frame = pd.read_csv(f, sep=sep, dtype=str, keep_default_na=False,
                            encoding="utf-8-sig", quoting=csv.QUOTE_NONE if f.suffix == ".tsv" else csv.QUOTE_MINIMAL)
        frame.columns = frame.columns.str.strip().str.removeprefix("ym:s:")
        frames.append(frame)
    v = pd.concat(frames, ignore_index=True)
    if "date" not in v and "dateTime" in v:
        v["date"] = v.dateTime.str[:10]
    if reference:
        # В образце идентификаторы заменены скалярами, включая заглушку у визитов без покупок.
        if not v.date.eq("2026-05-01").all():
            raise ValueError("Режим --reference рассчитан на образец за 01.05.2026")
        v["purchaseID"] = [repr([key] if array(rev) else [])
                           for key, rev in zip(v.purchaseID, v.purchaseRevenue)]
        for col in ITEMS:
            v[col] = "[]"
        v["source_ref"] = v["cross_device_last_significantUTMSource"]
    source = next((s for s in [SOURCE, "lastsignTrafficSource", "lastTrafficSource",
                               "trafficSource", "source_ref"] if s in v), SOURCE)
    required = ["visitID", "clientID", "date", "startURL", source] + ORDERS + ITEMS[:3]
    missing = set(required) - set(v)
    if missing:
        raise ValueError(f"Отсутствуют поля {sorted(missing)}")
    v["date"] = pd.to_datetime(v.date, errors="raise").dt.normalize()
    days = pd.DatetimeIndex([pd.Timestamp("2026-05-01")]) if reference else DAYS
    outside = (~v.date.isin(days)).sum()
    v = v[v.date.isin(days)].copy()
    if v.empty or v.visitID.duplicated().any() or v.visitID.isin(["", r"\N"]).any():
        raise ValueError("Нет визитов за июль или есть повторяющиеся / пустые visitID")
    v["source"] = v[source].replace(["", r"\N"], "Не указан")
    v["clientID"] = v.clientID.replace(["", "0", r"\N"], pd.NA)
    # Убираем UTM-метки и фрагменты, сохраняем домен и регистр пути.
    def landing(url):
        if url in ("", r"\N"):
            return "Не указана"
        u = urlsplit(url)
        return u.netloc.lower() + (u.path or "/")
    v["page"] = v.startURL.map(landing)
    notes = [("Поле источника", source), ("Визитов вне июля", int(outside)),
             ("Без clientID", int(v.clientID.isna().sum())),
             ("Без источника", int(v.source.eq("Не указан").sum())),
             ("Без страницы", int(v.page.eq("Не указана").sum()))]
    for field in ORDERS + ITEMS + ["purchaseCurrency"]:
        if field in v:
            v[field] = v[field].map(array)
    if ITEMS[-1] not in v:
        v[ITEMS[-1]] = v[ITEMS[0]].map(lambda ids: [1] * len(ids))
        notes.append(("Количество", "Нет поля количества. Принята одна единица на позицию."))
    if "purchaseCurrency" not in v:
        notes.append(("Валюта", "Поле отсутствует. Предполагается единая валюта RUB."))
        v["purchaseCurrency"] = v.purchaseID.map(lambda ids: ["RUB"] * len(ids))
    if reference:
        notes[0:2] = [("Поле источника", "UTMSource вместо отсутствующего TrafficSource"),
                      ("Ограничение", "Один день. Недельная динамика недоступна."),
                      ("Заказы", "Пустой purchaseRevenue означает отсутствие покупки в этом образце."),
                      ("Бренды", "productBrand не подтверждает продажу. Выручка по брендам недоступна."),
                      ("Страница входа", "Все значения startURL одинаковы. Детализация по страницам отсутствует.")]
    return v, notes, days, reference


def unpack(v, columns):
    # Длины массивов заказов и товаров различаются. Раскрываем их независимо.
    lengths = v[columns].apply(lambda col: col.map(len))
    if lengths.nunique(axis=1).gt(1).any():
        raise ValueError(f"Нарушено соответствие массивов {columns}")
    return v.loc[lengths.iloc[:, 0].gt(0), ["visitID"] + columns].explode(
        columns, ignore_index=True)


def numeric(series):
    result = pd.to_numeric(series, errors="raise").astype(float)
    if not result.map(math.isfinite).all() or result.lt(0).any():
        raise ValueError("Пустая, отрицательная или бесконечная цена / количество")
    return result


def aggregate(v, notes, days, reference):
    orders = unpack(v, ORDERS + ["purchaseCurrency"])
    items = unpack(v, ITEMS)
    orders["purchaseID"] = orders.purchaseID.astype(str)
    if orders.purchaseID.isin(["", "None"]).any() or orders.purchaseID.duplicated().any():
        raise ValueError("Проверьте пустые и повторные номера заказов до расчёта выручки")
    if not orders.purchaseCurrency.isin(["RUB", "RUR", "643"]).all():
        raise ValueError("Перед объединением выручки требуется проверить валюты и привести их к RUB")
    orders["revenue"] = numeric(orders.purchaseRevenue)
    items["purchaseID"] = items[ITEMS[0]].astype(str)
    linked = items.merge(orders[["visitID", "purchaseID"]], on=["visitID", "purchaseID"],
                         how="left", indicator=True, validate="many_to_one")
    if linked["_merge"].ne("both").any():
        raise ValueError("Есть товар без соответствующего заказа в визите")
    items["brand"] = items[ITEMS[1]].fillna("").astype(str).str.strip().replace("", "Без бренда")
    items["qty"] = numeric(items[ITEMS[-1]])
    items["amount"] = items.qty * numeric(items[ITEMS[2]])
    if (items.qty % 1 != 0).any() or items.qty.le(0).any():
        raise ValueError("Проверьте количество единиц товара")
    notes.extend([("Без бренда, позиций", int(items.brand.eq("Без бренда").sum())),
                  ("Нулевых позиций", int(items.amount.eq(0).sum())),
                  ("Заказов без товаров", int((~orders.purchaseID.isin(items.purchaseID)).sum())),
                  ("Разница сумм, руб", round(orders.revenue.sum() - items.amount.sum(), 2))])
    if reference:
        notes = notes[:-4]
        notes.append(("Единиц в заказах", sum(sum(array(a)) for a in v.purchaseProductQuantity)))
    # Снова одна строка на визит, в том числе для визитов без покупок.
    total = orders.groupby("visitID").agg(orders=("purchaseID", "size"), sales=("revenue", "sum"))
    v = v.join(total, on="visitID").fillna({"orders": 0, "sales": 0})
    v["converted"] = v.orders.gt(0)
    def metrics(key):
        m = v.groupby(key).agg(visits=("visitID", "size"), users=("clientID", "nunique"),
                               buyers=("converted", "sum"), orders=("orders", "sum"),
                               sales=("sales", "sum"))
        m["cr"] = m.buyers / m.visits
        m["rpv"] = m.sales / m.visits
        m["aov"] = m.sales / m.orders.where(m.orders.gt(0))
        return m
    sources = metrics("source").sort_values(["rpv", "visits"], ascending=False)
    pages = metrics("page").sort_values("visits", ascending=False)
    brands = items.groupby("brand").agg(units=("qty", "sum"), orders=("purchaseID", "nunique"),
                                         amount=("amount", "sum")).sort_values("amount", ascending=False)
    brands["share"] = brands.amount / brands.amount.sum() if brands.amount.sum() else float("nan")
    brands["per_order"] = brands.amount / brands.orders
    if reference:
        brands = v.groupby("productBrand").agg(mentions=("visitID","size")).rename_axis("label")
    daily = metrics("date").reindex(days).rename_axis("date")
    missing = int(daily.visits.isna().sum())
    notes.append(("Дней без строк", missing))
    # До подтверждения полноты не подменяем пропущенные даты нулевым трафиком.
    dau = None if missing else daily.users.mean()
    v["week"] = v.date - pd.to_timedelta(v.date.dt.weekday, unit="D")
    weeks = metrics("week")
    weeks["days"] = v.groupby("week").date.nunique()
    full = weeks.days.eq(7)
    comparable = full & full.shift(fill_value=False) & weeks.index.to_series().diff().dt.days.eq(7)
    for key in ["orders", "sales", "aov"]:
        prev = weeks[key].shift()
        weeks[key + "_wow"] = (weeks[key] / prev.where(prev.gt(0)) - 1).where(comparable)
    weeks.index = [f"{max(w, days[0]):%d.%m}–{min(w+pd.Timedelta(days=6), days[-1]):%d.%m}"
                   for w in weeks.index]
    weeks.index.name = "week"
    assert sources.orders.sum() == len(orders) and math.isclose(weeks.sales.sum(), orders.revenue.sum(), abs_tol=.01)
    return [sources, brands, daily, pages, weeks], notes, dau


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reference", action="store_true")
    args = parser.parse_args()
    save(args.output, *aggregate(*read_data(args.input, args.reference)), reference=args.reference)

