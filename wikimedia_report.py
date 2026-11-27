#!/usr/bin/env python3
"""集計CSVから可視化HTMLと通知文を作る。

テーマ別の直近7日と前7日の比較（棒グラフ＋表）と、伸び率の大きい
記事の一覧表で構成する。伸び率の表は、前7日が20件未満の記事を
除く（小さい母数では率が暴れるため）。

データは Wikimedia Analytics API（CC0 1.0）。表示義務はないが、
出典は末尾に明記する。

使い方: python3 wikimedia_report.py テーマ別日次.csv 出力.html 通知文.txt
（記事別の伸びCSVは、テーマ別日次CSVと同じディレクトリの
  wikimedia_article_growth.csv を読む）
"""
import csv
import html
import json
import os
import sys
import urllib.request
from collections import OrderedDict
from datetime import date, timedelta

SOURCE = "データ: Wikimedia Analytics API（CC0 1.0）をもとに Axioknot が集計・加工して作成"
SOURCE_URL = "https://wikimedia.org/api/rest_v1/"
COLOR = "#3b6ea5"
MIN_PREV = 20


def parse_date(s):
    y, m, d = (int(x) for x in s.split("-"))
    return date(y, m, d)


def load_theme_daily(path):
    rows = []
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            row["views"] = int(row["views"])
            row["articles"] = int(row["articles"])
            rows.append(row)
    return rows


def load_growth(path):
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            for k in ("views_total", "views_recent7", "views_prev7"):
                row[k] = int(row[k])
            row["growth_pct"] = float(row["growth_pct"]) if row["growth_pct"] != "" else None
            rows.append(row)
    return rows


def svg_bars(labels, values):
    w, h, pad = 960, 300, 44
    top = max(values.values()) if values else 1
    bw = (w - pad * 2) / max(len(labels), 1)
    parts = ['<svg viewBox="0 0 %d %d" xmlns="http://www.w3.org/2000/svg" role="img">' % (w, h)]
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#8A877C"/>' % (pad, h - pad, w - pad, h - pad))
    for i, b in enumerate(labels):
        v = values.get(b, 0)
        x = pad + i * bw
        bh = (h - pad * 2) * v / top if top else 0
        y = h - pad - bh
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"><title>%s: %s件</title></rect>'
                     % (x + 1, y, bw - 2, bh, COLOR, html.escape(b), format(v, ",")))
        parts.append('<text x="%.1f" y="%.1f" font-size="13" text-anchor="middle" fill="#1C1C1C">%s</text>'
                     % (x + bw / 2, y - 6, format(v, ",")))
        parts.append('<text x="%.1f" y="%d" font-size="12" text-anchor="middle" fill="#55534E">%s</text>'
                     % (x + bw / 2, h - pad + 16, html.escape(b)))
    parts.append("</svg>")
    return "".join(parts)


def render_page(title, kicker, h1, lede, body, foot):
    """共通レポートテンプレート（analysis-hub）でページを組み立てる。

    テンプレートが見つからない環境（パーツ単体での利用）では、
    最小限の埋め込み様式にフォールバックする。
    """
    here = os.path.dirname(os.path.abspath(__file__))
    tpl_path = os.path.join(here, "..", "analysis-hub", "report_template.html")
    try:
        with open(tpl_path, encoding="utf-8") as f:
            tpl = f.read()
    except OSError:
        tpl = None
    if tpl is None:
        return ("<!DOCTYPE html>\n<html lang=\"ja\"><head><meta charset=\"utf-8\">"
                "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
                "<title>%s</title></head><body><h1>%s</h1>%s%s<footer>%s</footer></body></html>"
                % (title, h1, lede, body, foot))
    page = tpl
    for key, val in (("{{TITLE}}", title), ("{{KICKER}}", kicker), ("{{H1}}", h1),
                     ("{{LEDE}}", lede), ("{{BODY}}", body), ("{{FOOT}}", foot)):
        page = page.replace(key, val)
    return page


def section(no, label, title, inner):
    return ('<section class="sec"><div class="sec-head">'
            '<span class="sec-no">%s</span><span class="sec-label">%s</span><h2>%s</h2>'
            '</div>%s</section>' % (no, label, title, inner))


def pct(v):
    if v is None:
        return "—"
    return "%+.1f%%" % v


def main(src, html_out, notify_out):
    rows = load_theme_daily(src)
    growth = load_growth(os.path.join(os.path.dirname(os.path.abspath(src)),
                                      "wikimedia_article_growth.csv"))
    if not rows:
        notify_text = "\n".join(["【Wikipedia閲覧動向】",
                                 "集計データがまだありません。収集の実行が前提です。",
                                 SOURCE])
        body = '<section class="sec"><p>集計データがまだありません。</p></section>'
        foot = "<p>%s</p>" % SOURCE
        html_doc = render_page("Wikipedia閲覧動向（日本語版）", "WIKIPEDIA / PAGEVIEWS",
                               "Wikipedia閲覧動向（日本語版）", "", body, foot)
        with open(html_out, "w", encoding="utf-8") as f:
            f.write(html_doc)
        with open(notify_out, "w", encoding="utf-8") as f:
            f.write(notify_text + "\n")
        print(notify_text)
        return

    dates = sorted({r["date"] for r in rows})
    end_d = parse_date(dates[-1])
    recent = {(end_d - timedelta(days=i)).isoformat() for i in range(7)}
    prev = {(end_d - timedelta(days=i)).isoformat() for i in range(7, 14)}

    themes = OrderedDict()
    for r in rows:
        t = themes.setdefault(r["theme"], {"recent": 0, "prev": 0, "articles": r["articles"]})
        if r["date"] in recent:
            t["recent"] += r["views"]
        elif r["date"] in prev:
            t["prev"] += r["views"]
    for t in themes.values():
        t["growth"] = None if t["prev"] == 0 else (t["recent"] - t["prev"]) / t["prev"] * 100

    total_recent = sum(t["recent"] for t in themes.values())
    n_articles = len(growth)
    lede = ('<p class="lede">監視 %sテーマ・%s記事。対象期間は %s 〜 %s（UTC日次）。'
            '直近7日の合計閲覧数は %s件です。</p>'
            % (len(themes), n_articles, dates[0], dates[-1], format(total_recent, ",")))

    chart = '<div class="chart">%s</div>' % svg_bars(
        list(themes.keys()), {k: v["recent"] for k, v in themes.items()})

    trs = []
    for name, t in themes.items():
        trs.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            html.escape(name), t["articles"], format(t["recent"], ","),
            format(t["prev"], ","), pct(t["growth"])))
    table = ('<div class="table-wrap"><table class="data"><thead><tr>'
             "<th>テーマ</th><th>監視記事</th><th>直近7日</th><th>前7日</th><th>増減率</th>"
             "</tr></thead><tbody>%s</tbody></table></div>" % "".join(trs))

    movers = [g for g in growth if g["growth_pct"] is not None and g["views_prev7"] >= MIN_PREV]
    movers.sort(key=lambda g: (-g["growth_pct"], -g["views_recent7"]))
    movers = movers[:12]
    if movers:
        gtrs = []
        for g in movers:
            gtrs.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                html.escape(g["article"]), html.escape(g["theme"]),
                format(g["views_recent7"], ","), format(g["views_prev7"], ","),
                pct(g["growth_pct"])))
        gtable = ('<div class="table-wrap"><table class="data"><thead><tr>'
                  "<th>記事</th><th>テーマ</th><th>直近7日</th><th>前7日</th><th>増減率</th>"
                  "</tr></thead><tbody>%s</tbody></table></div>" % "".join(gtrs))
    else:
        gtable = "<p>前7日が%s件以上の記事では、伸び率を出せる記事がまだありません。</p>" % MIN_PREV

    body = (section("01", "TRENDS", "テーマ別の閲覧数（直近7日）", chart + table)
            + section("02", "GROWTH", "伸び率の大きい記事（前7日 %s件以上）" % MIN_PREV, gtable))
    foot = '<p>%s<br>出典: <a href="%s">%s</a></p>' % (SOURCE, SOURCE_URL, SOURCE_URL)
    html_doc = render_page("Wikipedia閲覧動向（日本語版）", "WIKIPEDIA / PAGEVIEWS",
                           "Wikipedia閲覧動向（日本語版）", lede, body, foot)
    with open(html_out, "w", encoding="utf-8") as f:
        f.write(html_doc)

    lines = ["【Wikipedia閲覧動向（日本語版）】",
             "対象期間: %s 〜 %s（直近7日は %s まで）" % (dates[0], dates[-1], dates[-1]),
             "監視: %sテーマ・%s記事、直近7日の合計 %s件" % (len(themes), n_articles, format(total_recent, ",")),
             "テーマ別（直近7日／増減率）:"]
    for name, t in themes.items():
        lines.append("・%s: %s件（%s）" % (name, format(t["recent"], ","), pct(t["growth"])))
    if movers:
        lines.append("伸びた記事:")
        for g in movers[:5]:
            lines.append("・%s（%s） %s件（%s）" % (
                g["article"], g["theme"], format(g["views_recent7"], ","), pct(g["growth_pct"])))
    lines.append(SOURCE)
    notify_text = "\n".join(lines)
    with open(notify_out, "w", encoding="utf-8") as f:
        f.write(notify_text + "\n")
    print(notify_text)

    url = os.environ.get("DISCORD_WEBHOOK_URL")
    if url:
        req = urllib.request.Request(url, data=json.dumps({"content": notify_text}).encode(),
                                     headers={"Content-Type": "application/json", "User-Agent": "wikimedia-tools/0.1"})
        urllib.request.urlopen(req, timeout=30)
        print("notified: discord webhook")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
