# Search Console でインデックス登録されない問題の原因と直し方

2026年12月14日に、公開中のサイト（https://eigyo-map.pages.dev/）を外から読み込んで確認しました。Search Console の画面そのものは見ていません。

## 結論

原因は2つあります。

1. **（全ページ）URLの食い違い。** Cloudflare Pages は `/guide.html` を `/guide` へ転送（リダイレクト）します。ところが、各ページの canonical・サイトマップ・内部リンクは、転送される前の `.html` のURLを指しています。Googleには「サイトマップのURLは転送される」「転送先のページは、転送される前のURLが正規だと言っている」という、食い違った合図が届きます。そのため、どのURLも正規ページとして登録されにくくなっています。→ **このリポジトリのスクリプトで直せます（下の「直し方」）。**
2. **（12月11日に足した31本）ほぼ同じ文章の記事。** 確認した2本（警備・清掃の巡回、検針の巡回ルート）は、見出し5つと本文の文がほぼ同じで、職種の名前だけが違っていました。出典の欄も空です。Googleが「ほかのページと同じで、登録する価値が低い」と判断しやすい作りです。→ **書き直すか、まとめるかの判断が必要です（下の「内容の問題」）。**

## 1. 確認したこと（2026-12-14）

| 確認したURL | 実際に表示されたURL | ページの canonical |
|---|---|---|
| https://eigyo-map.pages.dev/guide.html | https://eigyo-map.pages.dev/guide | https://eigyo-map.pages.dev/guide.html |
| https://eigyo-map.pages.dev/kiji/mymap-tsukurikata.html | https://eigyo-map.pages.dev/kiji/mymap-tsukurikata | https://eigyo-map.pages.dev/kiji/mymap-tsukurikata.html |
| https://eigyo-map.pages.dev/kiji/keibi-seisou-junkai.html | https://eigyo-map.pages.dev/kiji/keibi-seisou-junkai | https://eigyo-map.pages.dev/kiji/keibi-seisou-junkai.html |
| https://eigyo-map.pages.dev/kiji/index.html | https://eigyo-map.pages.dev/kiji/ | https://eigyo-map.pages.dev/kiji/ （食い違いなし） |

- 公開中の sitemap.xml には94件のURLがあり、トップと「読みもの一覧」を除く92件が `.html` で終わっていました。どれも転送されるURLです。
- 各ページの og:url、JSON-LD（mainEntityOfPage・パンくず）、内部リンクも `.html` を指していました。
- `robots.txt`（すべて許可）、`noindex`（404ページだけ）、`_headers` には、登録を止める設定はありませんでした。

Search Console では、主に次の理由として表示されているはずです。

| Search Console の理由 | 今回の原因との関係 |
|---|---|
| ページにリダイレクトがあります | サイトマップの `.html` のURLです。直したあとも `.html` のURLはこの理由で残りますが、正常です（転送される前のURLは登録されなくてよい） |
| 代替ページ（適切な canonical タグあり） | 転送先の `/guide` が、canonical で `.html` を指しているためです。今回の修正でなくなる見込みです |
| 重複しています。Google により、ユーザーがマークしたページとは異なる正規ページが選択されました | 同じく食い違いが原因です。今回の修正でなくなる見込みです |
| クロール済み - インデックス未登録 | Googleが読んだうえで登録しなかったページです。主に内容の問題（2. の31本）が原因と考えられます |
| 検出 - インデックス未登録 | まだ読みに来ていないページです。新しいサイトでは、ページが多いと数週間かかることがあります |

## 2. このリポジトリで直したこと

- `tools/fix_pretty_urls.py`：サイトのフォルダの中で、次を `.html` なしのURLに書き換えるスクリプトです。何度実行しても結果は同じです。
  - canonical、og:url、JSON-LD のURL（例：`https://eigyo-map.pages.dev/kiji/mymap-tsukurikata.html` → `https://eigyo-map.pages.dev/kiji/mymap-tsukurikata`）
  - sitemap.xml のURL。記事には、JSON-LD の更新日を `<lastmod>` として付けます
  - 内部リンク（`href="guide.html"` → `href="guide"`、`href="index.html"` → `href="./"`）
  - Search Console の所有権確認ファイル（`google….html`）と、ほかのサイトへのリンクは変えません
- `tools/serve_like_pages.py`：Cloudflare Pages と同じURLの扱いで、サイトを手元に表示するサーバーです。`--crawl` を付けると、トップとサイトマップから全リンクをたどり、転送・404・canonical の食い違いを数えます。
- `eigyo-map-site.zip`：上のスクリプトを当てました。手元でCloudflareと同じ扱いのサーバーに載せて確かめた結果は次のとおりです。
  - 直す前は、サイトマップの70件のうち68件が転送（308）になりました
  - 直したあとは、70件すべてがそのまま表示（200）され、canonical もそれぞれのURLと一致しました
  - ブラウザで7ページを表示し、リンクもクリックしました。表示の崩れ・エラー・転送はありませんでした

## 3. 公開中のサイトに反映する手順

**注意：このリポジトリの zip は、公開中のサイトと中身が違います。** 公開中のサイトには、12月11日に足した31本があり、zip にはありません（逆に、PR #2 の新しい記事7本は、まだ公開されていません）。**zip をそのままデプロイすると、31本が消えます。** 公開中のサイトの元のフォルダ（`~/workspace/eigyo-map-site`）に、スクリプトを当ててください。

スクリプトは、このリポジトリの `claude/wonderful-dijkstra-lp6vwp` ブランチ（PR #2）の `tools/` にあります。Python 3 だけで動きます（追加のインストールは不要です）。このリポジトリのフォルダで実行してください。

```sh
# 1. 書き換える
python3 tools/fix_pretty_urls.py ~/workspace/eigyo-map-site
#    最後に「書き換え後の問題: 0 件」と出れば完了です（問題が出たら、その一覧を見せてください）

# 2.（任意）Cloudflare と同じ扱いで、全リンクをたどって確かめる
python3 tools/serve_like_pages.py ~/workspace/eigyo-map-site --crawl
#    「問題 0 件」と出れば完了です

# 3. いつもどおりデプロイする
cd ~/workspace/eigyo-map-site
python3 ~/workspace/custom-connectors/custom.cloudflare/bin/cf-wrangler.py pages deploy . --project-name eigyo-map --branch main
```

- 書き換えたあとは、内部リンクが `.html` なしになるので、ファイルをダブルクリックしてブラウザで開くと、リンク先が開けません。手元で見るときは `python3 tools/serve_like_pages.py ~/workspace/eigyo-map-site` で表示して、http://127.0.0.1:8788/ を開いてください。
- **新しい記事を足したら、デプロイの前に毎回 1. を実行してください。** 記事のひな形の canonical が `.html` のままだと、新しい記事でまた同じ食い違いが起きます。ひな形の canonical・og:url・JSON-LD を `.html` なしにしておけば、なお確実です。

## 4. デプロイしたあとに Search Console でやること

1. **サイトマップを送り直す。** 「サイトマップ」で `sitemap.xml` をもう一度送信します（同じURLのままでかまいません）。
2. **主なページのインデックス登録をリクエストする。** 上の「URL検査」に `.html` なしのURL（例：`https://eigyo-map.pages.dev/guide`）を入れ、「インデックス登録をリクエスト」を押します。1日に送れる数に上限があるので、トップ・読みもの一覧・アクセスを集めたい記事から、数本ずつにします。
3. **「修正を検証」を押す。** 「ページのインデックス登録」で、「代替ページ（適切な canonical タグあり）」などの理由を開き、「修正を検証」を押します。「ページにリダイレクトがあります」は、`.html` のURLが残るだけなので、そのままでかまいません。
4. **1〜4週間待って見直す。** 登録されたページ数が増えているか、「クロール済み - インデックス未登録」に何が残っているかを見ます。

## 5. 内容の問題（12月11日に足した31本）

公開中の「読みもの一覧」によると、12月11日に、次のような記事が31本足されています（警備・清掃の巡回、検針の巡回ルート、JA渉外、生保レディ、ガス保安点検、賃貸管理の巡回、雨の日・猛暑の日の回り方、営業地図アプリの比較 など）。

確認した2本（`keibi-seisou-junkai`・`kenshin-junkai-route`）は、次の点で、ほぼ同じ記事になっていました。

- 結論の箇条書き5つ、見出し5つ、FAQ4つが、同じ順番・同じ文で、職種の名前（「警備・清掃」「検針」）だけが違う
- 「出典」の見出しはあるが、出典の一覧が空（「いずれも2026年12月11日に確認しました」の一文だけ）
- その職種ならではの情報（法律・頻度・現場の事情など）がほとんどない

一覧の説明文を見ると、ほかの記事にも「〜は、〜リストを作って回る順番を決めるのが基本です」という同じ型の書き出しが並んでいます。Googleは、ほかのページとほぼ同じ内容のページを登録しないことがあり、こうしたページが多いとサイト全体の評価にも響くことがあります。次のどれかをおすすめします（判断をお願いします）。

1. **まとめる**：巡回の仕事（検針・警備・清掃・ガス点検・賃貸管理など）を1本の深い記事にまとめ、元の記事は `_redirects` でまとめ先へ転送する
2. **書き直す**：残す記事には、その職種ならではの情報（法律や点検の周期、現場の段取り、実際の例）と、実在する出典を足す
3. **いったん外す**：書き直すまで、`<meta name="robots" content="noindex">` を付けてサイトマップから外す

あわせて、公開中の `eigyo-chizu-app-hikaku`（営業地図アプリの比較）と `muryo-houmonsaki-app-erabikata`（無料で使える訪問先管理アプリの選び方）は、PR #2 の `eigyo-chizu-app-erabikata`（営業の地図アプリ・マッピングツールの選び方）と `kojin-eigyo-dougu`（顧客管理アプリの選び方）と狙う検索語が重なります。PR #2 を公開するときは、どちらかにまとめてください。
