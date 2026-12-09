---
name: qwen-image-2-1
description: >-
  OpenAI 互換 API 経由で Qwen-Image-2.1 による画像生成・画像編集・透過 PNG（RGBA）出力を行う。
  公式推奨のプロンプト設計（観察者視点の英語描写、文字引用、RGBA 定型句、複数参照タグ）を適用し、
  同梱スクリプト経由でコマンドミスなく安全に呼び出す。ユーザーが「画像を生成して」「イラストを作って」
  「透過素材を作って」「この画像を編集して」「Qwen Image で作って」などと依頼したときに使う。
license: MIT
compatibility: python3 (3.10 以上・標準ライブラリのみ) と OpenAI 互換の Qwen-Image-2.1 エンドポイントが必要
metadata:
  version: "0.1.0"
  author: doraemon-python
---

# Qwen-Image-2.1 画像生成・編集

任意の OpenAI 互換エンドポイント（Tailscale / LAN 上のリモートサーバー等）に対して、同梱の [scripts/generate.py](scripts/generate.py) を最小限のオプションで呼び出し、Qwen-Image-2.1 向けに最適化したプロンプトで画像を生成・編集する。

`curl` や Python の HTTP リクエストを毎回手書きせず、必ず同梱スクリプトを使う。

## 事前設定（エンドポイントの指定）

エンドポイント URL は以下の優先順位で解決される（いずれか 1 つを設定すればよい）。

1. CLI 引数: `--base-url http://<host>:<port>/v1`
2. 環境変数: `QWEN_IMAGE_2_1_BASE_URL`（フォールバック: `QWEN_IMAGE_BASE_URL`, `OPENAI_IMAGE_BASE_URL`, `OPENAI_BASE_URL`）
3. 設定ファイル: `~/.config/qwen-image-2.1/config.json`

```json
{
  "base_url": "http://<host>:<port>/v1",
  "model": "qwen-image-2.1-turbo"
}
```

認証が必要な環境では `QWEN_IMAGE_2_1_API_KEY`（または設定ファイルの `api_key`）を指定する。ローカル / Tailscale の認証なしエンドポイントでは省略できる。

## 手順

1. **要件を整理し、Qwen-Image-2.1 向けプロンプトを組み立てる**
   - 英語・現在形・三人称の「完成画像を観察して描写する文」で書く（タグ羅列や `"Generate a..."` の命令形は使わない）。
   - 記述順は **媒体と主題 → 背景・環境 → 構図 → 光の方向と雰囲気 → 質感・配色 → 除外条件**。
   - Turbo 系（`cfg_scale=1.0`）では `negative_prompt` が効かないため、不要な要素（`"no lettering, no watermark"` 等）はプロンプト末尾に直接書く。
   - 画像内に文字を入れる場合は `"..."` で囲み、文字不要の街並み・看板シーンでは `"no lettering, no text"` を明記する。
   - 透過 PNG が必要な場合は `--transparent` を付ける（公式の RGBA 定型句と PNG 出力が自動適用される）。
   - 画像編集で参照画像が **1 枚** のときはタグを使わず `"the image"` 等で参照し、**2 枚以上** のときは渡す順に **`<image1>`, `<image2>`, ...** を必ず使う。変えない要素は `Keep ... unchanged` で明示する。
   - 詳細なルール・比率テーブル・実例は [references/prompt-guide.md](references/prompt-guide.md) を参照する。

2. **同梱スクリプトを実行する**
   - まず接続確認が必要な場合:
     ```bash
     python3 <SKILL_DIR>/scripts/generate.py --health
     ```
   - 新規生成（Text-to-Image）:
     ```bash
     python3 <SKILL_DIR>/scripts/generate.py \
       -p "<英語プロンプト>" \
       --ratio 16:9 \
       -o output.png
     ```
   - 透過 PNG（RGBA）生成:
     ```bash
     python3 <SKILL_DIR>/scripts/generate.py \
       -p "<英語プロンプト>" \
       --transparent \
       -o sticker.png
     ```
   - 画像編集 / 複数参照合成（`--image` は最大 10 枚、指定順が `<image1>`, `<image2>`, ... に対応）:
     ```bash
     python3 <SKILL_DIR>/scripts/generate.py \
       -i base.png -i outfit.png \
       -p "Keep the person in <image1> unchanged... Dress them in the outfit from <image2>..." \
       -o edited.png
     ```
   - 解像度ティアは既定が `--resolution fast`（768px 基準）。高解像度が必要な場合のみ `--resolution standard`（1024px 基準）または `--resolution 2k`（公式ネイティブ 2K）を指定する。編集時は元画像の比率を維持するため、比率を変えたい場合以外は `--ratio` / `--size` を省略する。

3. **結果を報告する**
   - スクリプトが標準出力に返した保存先パスと、生成に使ったプロンプト・サイズ（および所要時間）をユーザーに伝える。
   - タイムアウトや接続エラーが出た場合は、標準エラーのメッセージを確認し、`--health` で疎通確認を行う。

## 参考資料

- 公式推奨プロンプト設計・比率表・失敗時の対処: [references/prompt-guide.md](references/prompt-guide.md)
