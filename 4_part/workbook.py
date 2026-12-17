"""Запись независимых срезов в Excel. Текст из выгрузки не исполняется как формула."""
import pandas as pd
import xlsxwriter

LABELS = dict(source="Источник", visits="Визиты", users="Пользователи", buyers="Визиты с заказом",
              orders="Заказы", sales="Выручка, руб", cr="Конверсия", rpv="руб / визит", aov="Ср. чек, руб",
              page="Страница входа", week="Период", days="Дней с данными", date="Дата",
              brand="Бренд", units="Единицы", amount="Сумма позиций, руб", share="Доля суммы",
              per_order="руб / заказ бренда", label="Значение productBrand", mentions="Визиты с меткой",
              orders_wow="Заказы, Δ", sales_wow="Выручка, Δ", aov_wow="Ср. чек, Δ")


def save(path, frames, notes, dau, reference=False):
    period = "Образец 01.05.2026" if reference else "Июль 2026"
    sources, brands, daily, pages, weeks = frames
    with xlsxwriter.Workbook(str(path), {"strings_to_formulas": False, "strings_to_urls": False}) as book:
        def fmt(**kw):
            return book.add_format(dict(font_name="Calibri", font_size=11, valign="vcenter") | kw)
        title = fmt(bg_color="#16324B", font_color="white", font_size=16, bold=True, indent=1)
        header = fmt(bg_color="#126D70", font_color="white", bold=True, align="center")
        hint = fmt(font_color="#354E64", bg_color="#EBF3F8", text_wrap=True, indent=1)
        key = fmt(font_color="#155C61", bg_color="#DAF1EB", bold=True, indent=1)
        value = fmt(font_size=17, bold=True, font_color="#16324B", indent=1)
        tabs = ["Источники", "Бренды", "По дням", "Страницы", "Недели"]
        ws = book.add_worksheet("Обзор")
        ws.hide_gridlines(2)
        ws.set_column("A:I", 15)
        ws.set_row(0, 37)
        ws.merge_range("A1:I1", "Продажи и аудитория    /    " + period, title)
        ws.merge_range("A2:I2", "Тестовый срез за один день. Источник определён по UTMSource. Валюта принята за RUB." if reference
                       else "Модель атрибуции указана на листе «Проверки». Даты относятся к началу визита.", hint)
        ws.set_row(1, 31)
        visits, orders, sales = sources.visits.sum(), sources.orders.sum(), sources.sales.sum()
        cards = [("Визиты", f"{visits:,}"), ("Заказы", f"{orders:,.0f}"), ("Выручка", f"{sales:,.2f} руб"),
                 ("Пользователей в день", "Нет данных" if dau is None else f"{dau:,.2f}"),
                 ("Конверсия визитов", f"{sources.buyers.sum()/visits:.2%}"), ("Доход на визит", f"{sales/visits:,.2f} руб")]
        for i, (name, number) in enumerate(cards):
            r, c = 3 + i // 3 * 3, i % 3 * 3
            ws.set_row(r, 22)
            ws.set_row(r+1, 32)
            ws.merge_range(r, c, r, c+2, name, key)
            ws.merge_range(r+1, c, r+1, c+2, number.replace(",", " ").replace(".", ","), value)
        desc = [
            "Рейтинг по выручке на визит. Учитывайте объём трафика и конверсию. Расходы на рекламу отсутствуют.",
            "Доступны только метки визитов. Ранжировать бренды по продажам нельзя." if reference else
            "Цена × количество единиц. В заказе может быть несколько брендов. Заказы по строкам не суммируются.",
            "Пользователи — уникальные clientID за сутки. Один человек может пользоваться несколькими браузерами.",
            "Рейтинг по визитам. Параметры запроса и фрагменты URL исключены.",
            "Понедельник — воскресенье. Изменения рассчитаны только для соседних полных недель при ненулевой базе."]
        for i, (tab, frame, note) in enumerate(zip(tabs, frames, desc)):
            sh = book.add_worksheet(tab)
            sh.hide_gridlines(2)
            sh.freeze_panes(4, 1)
            sh.set_tab_color("#16837D")
            data = frame.reset_index()
            last = len(data.columns) - 1
            sh.set_row(0, 34)
            sh.set_row(1, 42)
            sh.set_row(3, 26)
            sh.merge_range(0, 0, 0, last, tab + "    /    " + period, title)
            sh.merge_range(1, 0, 1, last, note, hint)
            for j, field in enumerate(data):
                width = 23 if j else (58 if field in ["page", "label"] else 31)
                sh.set_column(j, j, width)
                sh.write(3, j, LABELS[field], header)
                pattern = "#,##0"
                if field in ("sales", "rpv", "aov", "amount", "per_order"):
                    pattern = "#,##0.00"
                elif field in ("cr", "share") or field.endswith("_wow"):
                    pattern = "0.00%;[Red]-0.00%;0.00%"
                elif field == "date":
                    pattern = "dd.mm.yyyy"
                elif j == 0:
                    pattern = "General"
                styles = [fmt(bg_color=color, num_format=pattern, font_color="#16324B")
                          for color in ["#FFFFFF", "#F0F6FA"]]
                for k, val in enumerate(data[field]):
                    sh.write(4+k, j, None if pd.isna(val) else val, styles[k % 2])
                if len(data) and field in ["rpv", "amount", "visits"]:
                    sh.conditional_format(4, j, 3+len(data), j,
                                          {"type": "data_bar", "bar_color": "#9CD9D0"})
            if len(data):
                sh.autofilter(3, 0, 3+len(data), last)
            sh.set_landscape()
            sh.fit_to_pages(1, 0)
        chart = book.add_chart({"type": "bar"})
        n = min(8, len(sources))
        chart.add_series({"categories": ["Источники", 4, 0, n+3, 0],
                          "values": ["Источники", 4, 7, n+3, 7],
                          "fill": {"color": "#16837D"}, "border": {"none": True},
                          "data_labels": {"value": True, "num_format": "#,##0.00"}})
        chart.set_y_axis({"reverse": True})
        chart.set_title({"name": "Выручка на визит по источникам, руб"})
        chart.set_legend({"none": True})
        chart.set_size({"width": 843, "height": 300})
        ws.insert_chart("A10", chart)
        known = sources.drop(index="Не указан", errors="ignore")
        leader = str(known.index[0]) if len(known) and known.sales.sum() else "нет данных"
        for i, line in enumerate([
            "Лидер по выручке на визит среди известных источников — " + leader + ". Учитывайте объём выборки.",
            "По образцу нельзя оценить продажи брендов и динамику недель. На листе «Бренды» приведены только метки." if reference
            else "Доля бренда рассчитана от суммы товарных позиций. Доставка и скидки заказа могут менять итоговую выручку.",
            "Пустая ячейка означает, что показатель недоступен или сравнение некорректно. См. лист «Проверки»."]):
            ws.set_row(26+i, 30)
            ws.merge_range(26+i, 0, 26+i, 8, line, hint)
        ws.fit_to_pages(1, 1)
        checks = book.add_worksheet("Проверки")
        checks.hide_gridlines(2)
        checks.set_column("A:A", 32)
        checks.set_column("B:B", 91)
        checks.set_row(0, 36)
        checks.merge_range("A1:B1", "Контроль данных    /    " + period, title)
        for i, (label, val) in enumerate(notes, 2):
            checks.set_row(i, 32)
            checks.write(i, 0, label, key)
            checks.write(i, 1, val, hint)

