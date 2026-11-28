# 在庫切れ・入荷アラート

ネットショップを運営している方の、**「仕入れ先や競合の在庫を何度も見に行く作業」を自動にする**仕組みです。
商品ページを開いて在庫を確かめる作業がなくなり、売り切れや入荷の見落としを防げます。
在庫切れ・入荷・残りわずかになったときだけ、SlackやDiscordに届きます。

[![テスト](https://github.com/neloqir-dev/ec-stock-alert/actions/workflows/test.yml/badge.svg)](https://github.com/neloqir-dev/ec-stock-alert/actions/workflows/test.yml)

## デモ画面

**https://neloqir-dev.github.io/ec-stock-alert/**

商品ごとのボタンで在庫を動かすと、そのときに届く通知の見本が表示されます(画面の中だけの再現です)。

> デモ画面・スクリーンショット・出力サンプルのデータは、すべて説明用の**架空のデータ**です。商品名・店舗名・在庫数は実在のものではありません。

| パソコン | スマートフォン |
| --- | --- |
| ![パソコンでの一覧画面](docs/images/screenshot-desktop.png) | ![スマートフォンでの一覧画面](docs/images/screenshot-mobile.png) |

<!-- 操作の様子(GIF)をここに追加します: docs/images/demo.gif -->
<!-- ![操作の様子](docs/images/demo.gif) -->

## できること

- **見張る商品を、設定ファイルに書くだけで指定**できます(商品ページのURLから書けます)
- **3時間ごとに在庫を自動で確認**します(間隔は変更できます)
- **状態が変わったときだけ通知**します
  - 在庫切れになった
  - 入荷した
  - 残りわずかになった(「残り5個以下」などの基準は商品ごとに決められます)
- **同じ内容をくり返し通知しません。** 在庫切れが続いている間は、最初の1回だけ届きます
- **在庫の移り変わりを画面で確認**できます。いつ売り切れて、いつ入荷したかが帯とグラフで分かります
- **履歴と出来事をCSVで保存**できます。Excelでそのまま開けます
- パソコンをつけておく必要はありません。月額のサーバー費用もかかりません

店舗が在庫数を公開していない商品は、「在庫あり/在庫切れ」だけを見張ります。

## 出力サンプル

### 通知(Slack / Discord)

```
【在庫アラート】2026-11-26 00:00 変化 2件
✕ 在庫切れ 【サンプル】コーヒー豆 ブレンド 1kg(前回 残り1個)
△ 残りわずか 【サンプル】洗濯洗剤 詰め替え 大容量:残り9個(前回 残り11個)
一覧画面: https://neloqir-dev.github.io/ec-stock-alert/
```

```
【在庫アラート】2026-11-26 03:00 変化 1件
○ 入荷 【サンプル】コーヒー豆 ブレンド 1kg:残り40個(前回 残り0個)
一覧画面: https://neloqir-dev.github.io/ec-stock-alert/
```

状態が変わらなかった回は通知しません。

### 出来事の一覧(CSV)

通知した出来事の記録です。全体は [sample/events.csv](sample/events.csv) にあります。

| 日時 | 商品ID | 商品名 | 出来事 | 前の在庫数 | 今の在庫数 |
| --- | --- | --- | --- | --- | --- |
| 2026-11-26 00:00 | coffee-beans-1kg | 【サンプル】コーヒー豆 ブレンド 1kg | 在庫切れ | 1 | 0 |
| 2026-11-26 00:00 | laundry-detergent-refill | 【サンプル】洗濯洗剤 詰め替え 大容量 | 残りわずか | 11 | 9 |
| 2026-11-26 03:00 | coffee-beans-1kg | 【サンプル】コーヒー豆 ブレンド 1kg | 入荷 | 0 | 40 |

### 在庫の履歴(CSV)

在庫数か状態が変わったときだけ、1行ずつ増えます。全体は [sample/history.csv](sample/history.csv) にあります。

| 日時 | 商品ID | 商品名 | 状態 | 在庫数 | 店舗名 | 商品URL |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-25 06:00 | wireless-earphones | 【サンプル】ワイヤレスイヤホン | 残りわずか | 2 | サンプル商店B | |
| 2026-11-25 18:00 | wireless-earphones | 【サンプル】ワイヤレスイヤホン | 残りわずか | 1 | サンプル商店B | |
| 2026-11-26 12:00 | wireless-earphones | 【サンプル】ワイヤレスイヤホン | 在庫切れ | 0 | サンプル商店B | |

## 仕組み

```mermaid
flowchart LR
    A["設定ファイル<br>見張る商品と基準"] --> B["3時間ごとに<br>自動で起動"]
    B --> C["公式APIから<br>在庫を取得"]
    C --> D["前回の状態と<br>比べる"]
    D -->|状態が変わった| E["Slack / Discord<br>に通知"]
    D -->|変化あり| F["履歴に追記<br>(CSV)"]
    F --> G["一覧画面<br>帯・グラフ・CSV保存"]
```

GitHub の無料の機能だけで動きます。常時動かすサーバーやデータベースは使っていません。
[競合価格チェッカー](https://github.com/neloqir-dev/ec-price-checker)と同じ土台(再試行・通知・定期実行)を使っています。

### 運用面の工夫

| 項目 | 内容 |
| --- | --- |
| 定期実行 | GitHub Actions が3時間ごとに起動します。混雑により数分〜数十分遅れることがあります |
| 通知の重複防止 | 「状態が変わった瞬間」だけを通知します。在庫切れが続いても、通知は1回です |
| 再試行 | 通信に失敗したら、2秒・4秒と間隔を広げて3回まで自動でやり直します |
| 失敗時の通知 | やり直しても確認できなかった商品は、商品名と理由を通知します。同じ失敗が続く間は、くり返し通知しません |
| 一部が失敗しても止まらない | 1つの商品で失敗しても、ほかの商品の確認は続けます |
| 記録を増やしすぎない | 変化があったときだけ履歴に行を足すので、長く動かしてもファイルが膨らみません |
| ログ | 実行のたびに、成功・失敗・変化の件数を `docs/data/run_log.csv` に残します。詳しい記録は GitHub Actions の画面で確認できます |
| 秘密情報の管理 | APIのIDや通知先のURLはコードに書かず、GitHub Secrets で管理します |
| 自動テスト | コードを変更するたびに、テストが自動で走ります |

## 規約の順守と、相手サーバーへの配慮

- **公式APIだけを使います。** 取得元は [Yahoo!ショッピング 商品コード検索API](https://developer.yahoo.co.jp/webapi/shopping/shopping/v1/itemlookup.html) です。商品ページを機械的に読み取る方法(スクレイピング)は使っていません
- **アクセス間隔を空けています。** APIの制限は「1秒に1回まで」ですが、1.5秒以上空けて、1商品につき1回だけ問い合わせます
- **保存する情報は最小限です。** 在庫の状態・在庫数・店舗名・商品ページのURLだけを記録し、商品説明や画像は保存しません
- **クレジットを表示します。** 実データを表示するときは、Yahoo! JAPAN が定める表記を画面の下に表示します
- **公開デモは架空のデータです。** 実在の店舗の在庫の履歴は公開していません。APIのIDを登録すると、実データの記録に切り替わります
- 楽天市場のAPIは、規約上の利用目的がこの用途と合わないため、対象にしていません

実際の業務で使う場合は、利用者ご自身のAPI登録と、提供元の利用条件(商用利用の扱いなど)の確認が必要です。

## セットアップ手順

### 1. まず手元で試す(APIの登録は不要)

Python 3.12 以上が必要です。追加のライブラリは不要です。

```bash
git clone https://github.com/neloqir-dev/ec-stock-alert.git
cd ec-stock-alert
PYTHONPATH=src python -m stock_alert.main --source sample --data-dir trial --dry-run
```

架空のデータで処理が一通り動き、`trial` フォルダに履歴のCSVができます。確認が済んだら `trial` フォルダは削除してください。

### 2. 実際の商品を見張る

1. [Yahoo!デベロッパーネットワーク](https://developer.yahoo.co.jp/)でアプリケーションを登録し、Client ID を発行します
2. `.env.example` を `.env` という名前でコピーし、Client ID と通知先のURLを書きます
3. `config/products.toml` に、見張りたい商品を書きます。`item_code` は商品ページのURLから作れます

   ```toml
   # https://store.shopping.yahoo.co.jp/example-store/abc-123.html の場合
   [[products]]
   id = "coffee-1kg"
   name = "コーヒー豆 1kg"
   item_code = "example-store_abc-123"
   low_stock = 5
   ```

4. 動かします(`--dry-run` を付けると、通知を送らずに内容だけ確認できます)

   ```bash
   PYTHONPATH=src python -m stock_alert.main --dry-run
   python -m http.server 8000 --directory docs
   ```

   ブラウザで http://localhost:8000 を開くと、一覧画面で結果を確認できます。

### 3. GitHub上で定期的に動かす

1. リポジトリの Settings → Secrets and variables → Actions で、次を登録します

   | 種類 | 名前 | 内容 |
   | --- | --- | --- |
   | Secret | `YAHOO_APP_ID` | Yahoo! の Client ID |
   | Secret | `SLACK_WEBHOOK_URL` | Slackの通知先(使う場合) |
   | Secret | `DISCORD_WEBHOOK_URL` | Discordの通知先(使う場合) |
   | Variable | `SITE_URL` | 一覧画面のURL(通知に載せる場合) |

   `YAHOO_APP_ID` を登録すると、次の回から自動確認が始まります。未登録の間は確認を行わず、画面にはサンプルデータが表示されます。最初の確認のときに、サンプルの記録は自動で消え、実データだけが記録されます。

2. Settings → Pages で、公開元を「main ブランチの /docs フォルダ」にします
3. Actions の「在庫の定期確認」から「Run workflow」を押すと、すぐに1回動かせます

確認の間隔を変えたいときは、`.github/workflows/check.yml` の `cron` の行を書きかえます。

### テストの実行

```bash
pip install pytest
pytest
```

## 同様の仕組みの構築をお受けします

「自社の商品で使いたい」「自店舗の在庫が減ったら知らせてほしい」「通知先をメールやLINEにしたい」といったご相談を承ります。

- 連絡先: [info@neloqir.com](mailto:info@neloqir.com)
- ほかの作品: [https://neloqir-dev.github.io/](https://neloqir-dev.github.io/)

## ライセンス

[MIT License](LICENSE)
