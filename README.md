# wikimedia-tools

Wikimedia Analytics API で、日本語版 Wikipedia の監視テーマ記事の日次ページビューを取得して蓄積し、テーマ別の推移と記事の伸びを集計して、可視化HTMLと通知文を作る道具です。Python の標準ライブラリだけで動きます。

## ファイル

- `wikimedia_collect.py`：`themes.json` で定義した監視記事について、直近35日分の日次ページビューを取得し、スナップショットJSONで保存します
- `themes.json`：監視テーマと記事の定義です。技術・AI／ゲーム／仕事・転職／お金・制度の4テーマ・20記事から始めています。書き換える場合は、`project`（対象の Wikipedia）と `themes`（テーマ名 `theme` と記事名の配列 `articles`）の形を保ち、記事名は、リダイレクト名ではなく記事本体の名前で書きます（リダイレクトの閲覧数は記事本体の閲覧数に合算されません）
- `wikimedia_aggregate.py`：蓄積したスナップショットから、テーマ×日付の合計（`wikimedia_theme_daily.csv`）と、記事ごとの直近7日・前7日・増減率（`wikimedia_article_growth.csv`）を作ります。スナップショット間で重なる日付は、最も新しい取得値を正として重複を除きます
- `wikimedia_report.py`：テーマ別の直近7日の棒グラフと表、伸び率の大きい記事の一覧表のHTMLと、通知文を作ります。環境変数 `DISCORD_WEBHOOK_URL` が設定されていれば、通知文を Discord にも送ります

## 使い方

```sh
# 1. ページビューを取得する（保存先に pageviews_YYYYMMDD.json ができます。日付は日本時間の取得日です）
python3 wikimedia_collect.py data/

# 2. 集計する（data/ 内の全スナップショットを読みます）
python3 wikimedia_aggregate.py data/ derived/

# 3. 可視化と通知文を作る
python3 wikimedia_report.py derived/wikimedia_theme_daily.csv wikimedia_report.html wikimedia_notify.txt
```

API キーや利用申請は不要です。取得範囲を変える場合は `python3 wikimedia_collect.py data/ --days 60` のように指定できます。

## 集計の読み方

- ページビューは UTC 日次で、取得範囲の末日は UTC の昨日までです。API へのデータの反映は、公式ドキュメントでは集計期間の終了後、通常は数時間以内とされています（問題がある場合は24時間以上かかることがあります）
- 伸び率（増減率）は、蓄積全体の最終日を末日とする直近7日と前7日の合計の比較です。レポートの記事表では、前7日が20件未満の記事を除いています（小さい母数では率が暴れるため）
- アクセス種別は all-access（全デバイス合計）、エージェント種別は user で固定しています。user は、ボットを名乗るアクセス（spider）と推定ルールで自動判定されたアクセス（automated）を除いた区分です

## データの出典と利用条件

データは Wikimedia Analytics API（wikimedia.org/api/rest_v1）から取得しています。公式の Access Policy により、API が提供するデータは CC0 1.0 で提供されており、蓄積・集計の公開・商用利用ができます。

- Access Policy: https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/access-policy.html

API の作法として、全リクエストに連絡先を含む User-Agent を付け、逐次リクエストで間隔を空けています。User-Agent の連絡先は `wikimedia_collect.py` の `UA` 定数に入っています。使うときは自分の連絡先に書き換えてください。

## ライセンス

MIT License です。詳しくは LICENSE を見てください。
