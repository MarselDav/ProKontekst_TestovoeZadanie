"""Автономная проверка без токена, сетевых вызовов и реальных данных."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

import pandas as pd
import requests

from download import SOURCE, download
from report import DAYS, aggregate, read_data
from workbook import save


def example(day):
    # Покупка на 100 рублей у двух брендов и второй заказ на 50.
    return dict(visitID=str(day.day), date=str(day.date()), clientID="1234567891234567890",
                startURL="https://example.org/catalog?utm_campaign=test",
                purchaseID=[f"a{day.day}", f"b{day.day}"], purchaseRevenue=[100, 50],
                purchaseCurrency=["RUB", "RUB"], purchasedProductBrand=["X", "Y", "X"],
                purchasedProductPurchaseID=[f"a{day.day}", f"a{day.day}", f"b{day.day}"],
                purchasedProductPrice=[30, 40, 50], purchasedProductQuantity=[2, 1, 1],
                purchasedProductID=["1","2","3"], **{SOURCE: "organic"})


def response(data=None, content=None):
    r = MagicMock()
    r.json.return_value = data
    r.__enter__.return_value = r
    r.iter_content.return_value = [content]
    return r


def test_all():
    with TemporaryDirectory() as tmp:
        df = pd.DataFrame([example(d) for d in DAYS]).add_prefix("ym:s:")
        parts = [part.to_csv(sep="\t", index=False).encode() for part in (df[:12], df[12:])]
        session = MagicMock()
        session.request.side_effect = [
            response({"log_request_evaluation": {"possible": True}}),
            response({"log_request": {"request_id": 77}}),
            response({"log_request": {"status": "created"}}),
            response({"log_request": {"status": "processed", "parts": [{"part_number": 1}, {"part_number": 0}]}}),
            response(content=parts[0]), response(content=parts[1]), response({})]
        with patch("download.time.sleep"):
            path = download("123", "test", tmp, session=session)
        assert session.request.call_args.args[1].endswith("/77/clean")
        frames, notes, dau = aggregate(*read_data(path))
        src, brands, daily, pages, weeks = frames
        assert dau == 1 and src.orders.sum() == 62 and src.sales.sum() == 4650
        assert brands.loc["X", "amount"] == 3410 and brands.loc["Y", "amount"] == 1240
        assert brands.units.sum() == 124 and pages.index[0] == "example.org/catalog"
        assert weeks.sales_wow.dropna().tolist() == [0, 0]
        save(Path(tmp) / "test.xlsx", frames, notes, dau)
        for field in ["purchaseID", "purchaseRevenue", "purchaseCurrency",
                      "purchasedProductBrand", "purchasedProductPurchaseID",
                      "purchasedProductPrice", "purchasedProductQuantity", "purchasedProductID"]:
            df["ym:s:" + field] = "[]"
        file = Path(tmp) / "empty.csv"
        df.iloc[:30].to_csv(file, index=False)
        frames, notes, dau = aggregate(*read_data(file))
        assert dau is None and frames[1].empty and frames[0].sales.sum() == 0
        save(Path(tmp) / "empty.xlsx", frames, notes, dau)
        df["ym:s:purchaseRevenue"] = "[1]"
        df.to_csv(file, index=False)
        try:
            aggregate(*read_data(file))
        except ValueError as exc:
            assert "массивов" in str(exc)
        else:
            raise AssertionError("Ожидалась ошибка длины массивов")


if __name__ == "__main__":
    test_all()
    print("OK")

