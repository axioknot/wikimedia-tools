#!/usr/bin/env python3
"""Wikimedia Analytics API で、日本語版 Wikipedia の監視テーマ記事の
日次ページビューを取得し、蓄積する。

仕様は公式ドキュメントに基づく:
  記事別ページビュー:
    GET https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/
        {project}/{access}/{agent}/{article}/daily/{start}/{end}
    project=ja.wikipedia.org、access=all-access（desktop / mobile-web /
    mobile-app に分解も可）、agent=user（人による閲覧のみ）。
    国別の内訳はプロジェクト単位の別集計で提供されるが、記事別系列
    には含まれないため本パーツでは扱わない。
  利用条件: 公式 Access Policy が「Data provided by the API is
    available under the CC0 1.0 license」と明記。蓄積・集計公開・
    商用すべて可（表示義務もなし）。
    全リクエストに連絡先を含む User-Agent ヘッダが必須（なしだと
    遮断され得る）。レート制限はクライアントの識別によるため、
    逐次リクエスト＋間隔を空けて安全側に倒す。
    出典: https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/access-policy.html

監視テーマと記事は themes.json（このスクリプトと同じ場所）で定義する。
既存の蓄積と組み合わせられる領域（技術・ゲーム・仕事/転職・お金/制度）
から小さく始めている。記事タイトルは日本語版 Wikipedia の正式名。

取得範囲は直近 --days 日（既定35日。週次収集で直近7日と前7日の
比較に使う分＋履歴）。データは UTC 日次で、公開は約1日遅れるため、
範囲の末日は UTC の昨日までにする。

使い方:
  python3 wikimedia_collect.py 出力先ディレクトリ [--days 35] [--themes パス]
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article"
UA = "wikimedia-tools/0.1 (public data accumulation; contact: accounts@axioknot.com)"
SLEEP = 0.35
JST = timezone(timedelta(hours=9))


def fetch_article(project, article, start, end):
    """1記事分の日次ページビューを返す。記事が無い場合は None。"""
    title = urllib.parse.quote(article.replace(" ", "_"), safe="")
    url = "%s/%s/all-access/user/%s/daily/%s/%s" % (API, project, title, start, end)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8")).get("items", [])
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        body = e.read().decode("utf-8", "ignore")[:300]
        print(f"HTTP {e.code} article={article}: {body}", file=sys.stderr)
        sys.exit(1)


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(2)
    out_dir = args[0]

    def opt(name, default=None):
        if name in args:
            return args[args.index(name) + 1]
        return default

    days = int(opt("--days", "35"))
    themes_path = opt("--themes", os.path.join(os.path.dirname(os.path.abspath(__file__)), "themes.json"))
    with open(themes_path, encoding="utf-8") as f:
        conf = json.load(f)
    project = conf.get("project", "ja.wikipedia.org")

    end_d = datetime.now(timezone.utc).date() - timedelta(days=1)
    start_d = end_d - timedelta(days=days - 1)
    start = start_d.strftime("%Y%m%d")
    end = end_d.strftime("%Y%m%d")

    os.makedirs(out_dir, exist_ok=True)
    records = []
    not_found = []
    article_count = 0
    for group in conf["themes"]:
        theme = group["theme"]
        for article in group["articles"]:
            items = fetch_article(project, article, start, end)
            article_count += 1
            if items is None:
                not_found.append(article)
                time.sleep(SLEEP)
                continue
            for it in items:
                ts = it["timestamp"]  # YYYYMMDDHH (UTC日次)
                records.append({
                    "article": it["article"],
                    "theme": theme,
                    "date": "%s-%s-%s" % (ts[0:4], ts[4:6], ts[6:8]),
                    "views": it["views"],
                })
            time.sleep(SLEEP)
    records.sort(key=lambda r: (r["theme"], r["article"], r["date"]))
    print(f"articles: {article_count}, records: {len(records)}, not_found: {not_found}")

    stamp = datetime.now(JST).strftime("%Y%m%d")
    snap_path = os.path.join(out_dir, f"pageviews_{stamp}.json")
    snap = {
        "collected_at": datetime.now(JST).strftime("%Y-%m-%dT%H:%M:%S%z"),
        "project": project, "access": "all-access", "agent": "user",
        "range": [start_d.isoformat(), end_d.isoformat()],
        "source": "Wikimedia Analytics API (wikimedia.org/api/rest_v1), CC0 1.0",
        "articles": article_count, "not_found": not_found,
        "records": records,
    }
    with open(snap_path, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False)
    print(f"saved: {snap_path}")

    rec = {"at": snap["collected_at"], "articles": article_count,
           "records": len(records), "not_found": not_found,
           "range": snap["range"], "file": os.path.basename(snap_path)}
    with open(os.path.join(out_dir, "runs.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"total: {len(records)} records, {article_count} articles, "
          f"period {start_d.isoformat()}..{end_d.isoformat()}")


if __name__ == "__main__":
    main()
