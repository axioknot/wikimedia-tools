#!/usr/bin/env python3
"""Wikimedia の蓄積スナップショット（pageviews_YYYYMMDD.json）から、
テーマ別の日次推移と、記事別の伸びの集計CSVを作る。

スナップショットは取得範囲が重なるため、(記事, 日付) で重複を除き、
最も新しいスナップショットの値を正とする（API 側で数値が改訂される
場合があるため）。

伸びの窓は、蓄積全体の最終日を末日として「直近7日」と「前7日」を
切り、合計と増減率を出す。窓内に記録がない日は 0 として数える。

出力（出力先ディレクトリに2ファイル）:
  wikimedia_theme_daily.csv   テーマ×日付の閲覧数合計
  wikimedia_article_growth.csv 記事ごとの合計・直近7日・前7日・増減率

使い方: python3 wikimedia_aggregate.py 入力ディレクトリ 出力先ディレクトリ
データ: Wikimedia Analytics API（CC0 1.0）
"""
import csv
import glob
import json
import os
import sys
from datetime import date, timedelta


def parse_date(s):
    y, m, d = (int(x) for x in s.split("-"))
    return date(y, m, d)


def main(src_dir, out_dir):
    files = sorted(glob.glob(os.path.join(src_dir, "pageviews_*.json")))
    if not files:
        print("no pageviews_*.json found", file=sys.stderr)
        sys.exit(1)
    series = {}   # (article, date_str) -> (theme, views)
    for path in files:
        with open(path, encoding="utf-8") as f:
            snap = json.load(f)
        for r in snap.get("records", []):
            series[(r["article"], r["date"])] = (r["theme"], int(r["views"]))
    if not series:
        print("no records in snapshots", file=sys.stderr)
        sys.exit(1)

    all_dates = sorted({d for (_a, d) in series})
    end_d = parse_date(all_dates[-1])
    recent = {(end_d - timedelta(days=i)).isoformat() for i in range(7)}
    prev = {(end_d - timedelta(days=i)).isoformat() for i in range(7, 14)}

    # テーマ×日付
    theme_daily = {}
    theme_articles = {}
    for (article, d), (theme, views) in series.items():
        key = (theme, d)
        theme_daily[key] = theme_daily.get(key, 0) + views
        theme_articles.setdefault(theme, set()).add(article)
    os.makedirs(out_dir, exist_ok=True)
    theme_path = os.path.join(out_dir, "wikimedia_theme_daily.csv")
    with open(theme_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["theme", "date", "views", "articles"])
        for (theme, d) in sorted(theme_daily):
            w.writerow([theme, d, theme_daily[(theme, d)], len(theme_articles[theme])])

    # 記事別の伸び
    per_article = {}
    for (article, d), (theme, views) in series.items():
        a = per_article.setdefault(article, {"theme": theme, "total": 0, "days": 0,
                                             "recent": 0, "prev": 0,
                                             "first": d, "last": d})
        a["total"] += views
        a["days"] += 1
        a["first"] = min(a["first"], d)
        a["last"] = max(a["last"], d)
        if d in recent:
            a["recent"] += views
        elif d in prev:
            a["prev"] += views
    growth_path = os.path.join(out_dir, "wikimedia_article_growth.csv")
    with open(growth_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["article", "theme", "first_date", "last_date", "days_covered",
                    "views_total", "views_recent7", "views_prev7", "growth_pct", "avg_daily"])
        for article, a in sorted(per_article.items(),
                                 key=lambda kv: (kv[1]["theme"], -kv[1]["recent"])):
            growth = "" if a["prev"] == 0 else round((a["recent"] - a["prev"]) / a["prev"] * 100, 1)
            w.writerow([article, a["theme"], a["first"], a["last"], a["days"],
                        a["total"], a["recent"], a["prev"], growth,
                        round(a["total"] / a["days"], 1) if a["days"] else ""])
    print(f"snapshots: {len(files)}, articles: {len(per_article)}, "
          f"records(deduped): {len(series)}, period: {all_dates[0]}..{all_dates[-1]} "
          f"-> {theme_path}, {growth_path}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
