# Qwen-Image-2.1 プロンプト設計ガイド

Qwen-Image-2.1 の公式 README および公式プロンプトリライター（`Qwen-Image-2.1-PE-T2I` / `Qwen-Image-2.1-PE-I2I`）の設計方針に基づくプロンプト作成ルール。

## 1. Text-to-Image（新規生成）の基本原則

Qwen-Image-2.1 のテキストエンコーダは LLM（Qwen3-VL）であり、語順・前置詞・引用符を文字どおり解釈する。

- **英語・現在形・三人称の「観察者描写」で書く**
  - 完成した画像を目の前で観察して描写するように書く（`"Generate a..."`, `"Create an image of..."` のような命令形や、`"masterpiece, 8k, ultra detailed, no noise"` のようなタグ羅列・品質ワードは避ける）。
- **推奨する記述順**
  1. **媒体と主題（最優先）**: 冒頭でスタイル・媒体（写真、水彩、ベクターイラスト、UI モックアップ等）と主役を明示する。冒頭の媒体指定が画像全体を支配する。
  2. **背景・環境**: 場所、時代、天候、周囲の要素。
  3. **構図・フレーミング**: クローズアップ / ミディアムショット / 俯瞰、被写体の配置、余白の位置。
  4. **光の方向と雰囲気**: 単なる `"dramatic light"` ではなく `"lit from the left by warm afternoon sunlight, casting soft shadows"` のように光の方向と質を書く。
  5. **質感・配色**: 素材感、線画の特徴、カラーパレット。
  6. **除外条件（プロンプト末尾に明記）**: Turbo モデル（`cfg_scale=1.0`）では `negative_prompt` が効かないため、不要要素はポジティブプロンプト内に `"no lettering, no watermark, no extra objects"` のように直接書く。
- **長さの使い分け**
  - **単純な被写体・アイコン・単体商品**: 1〜3 文の簡潔な描写。
  - **ポスター・レイアウト・複雑なシーン**: 要素の位置関係・文字・配色・光まで具体的に書き下す詳細な段落。

### T2I プロンプト例

```text
A studio product photograph of a single clear glass perfume bottle with a matte black cap centered on a dark honed marble surface. Soft charcoal backdrop with subtle light gradients and faint reflections on the stone. Close-up eye-level framing with generous negative space at the top. Lit from the upper left by soft diffused studio light, producing crisp highlights along the glass edges and gentle shadows to the right. Minimal luxury aesthetic, realistic glass refraction, no logos, no lettering, no watermark.
```

## 2. 画像内の文字描画（タイポグラフィ）

- 描画させたい文字列は**必ずダブルクォーテーション `"..."` で囲み**、配置場所・書体・色・質感を併記する。
  - 例: `A neon shop sign above the entrance reads "OPEN ALL NIGHT" in warm pink glowing tube lettering.`
- 店舗外観・看板・ポスター・画面などを含むシーンで**文字を出したくない場合**は、モデルが勝手に看板文字を生成しやすいため、明示的に `"no lettering, no text, no signage"` を入れる。

## 3. 透過 PNG（RGBA）生成

Qwen-Image-2.1 は透過チャンネル（RGBA）をネイティブに生成できる。単なる `"transparent background"` だけでは不安定なため、公式 README 推奨の定型句で挟む。

```text
This is an RGBA image with transparency. <描写内容>. The image has alpha channel and the background is transparent.
```

`scripts/generate.py` に `--transparent` を渡すと、この定型句の自動付与・`background: "transparent"`・PNG 出力をまとめて適用する。

## 4. 画像編集・マルチ参照合成（Image Edit）

Qwen-Image-2.1 は最大 10 枚の参照画像を入力できる。公式 `PE-I2I` のルールに従い、入力枚数で参照方法を使い分ける。

- **単一画像（`--image` が 1 枚）の場合**
  - `<image1>` タグは**使わない**。`"the image"`, `"the person in the image"` のように自然に言及する。
- **複数画像（`--image` が 2 枚以上）の場合**
  - `--image` を渡した順に **`<image1>`, `<image2>`, ...** のタグを必ず使う。
  - `"the first image"`, `"image A"`, `"1枚目の画像"` などの自然言語参照は使わない。
- **維持句（Preserve Clause）を必ず書く**
  - 変えない要素（顔、髪型、姿勢、背景、商品形状、ライティング等）を明示的に固定し、変える要素だけを具体的に記述する。
- **アスペクト比の扱い**
  - 既存画像をそのまま編集する場合は `--size` / `--ratio` を省略し、元画像の比率を引き継ぐ。
  - 複数画像から新しい構図に合成する場合のみ `--ratio` や `--size` を明示する。

### 複数参照の編集プロンプト例

```text
Keep the man in <image1> unchanged: his face, hairstyle, expression, standing pose, and the plain white studio backdrop remain identical. Dress him in the tan canvas utility vest and cream hoodie from <image2>, replacing his blue sweatshirt while keeping his olive cargo pants. Match the soft even studio lighting and natural fabric folds of <image1>.
```

## 5. 解像度・アスペクト比プリセット

サイズは 32 の倍数で指定する。`scripts/generate.py` では `--ratio` と `--resolution` の組み合わせで自動選択できる。

| アスペクト比 | `fast`（既定・CPU/ハイブリッド向け） | `standard` | `2k`（公式ネイティブ 2K） |
| --- | --- | --- | --- |
| `1:1` | `768x768` | `1024x1024` | `2048x2048` |
| `4:3` | `896x672` | `1152x864` | `2400x1792` |
| `3:4` | `672x896` | `864x1152` | `1792x2400` |
| `3:2` | `960x640` | `1248x832` | `2528x1696` |
| `2:3` | `640x960` | `832x1248` | `1696x2528` |
| `16:9` | `1024x576` | `1344x768` | `2752x1536` |
| `9:16` | `576x1024` | `768x1344` | `1536x2752` |

## 6. よくある失敗と対処

- **文字化け・意図しない看板文字が出る**: 文字を入れたい場合は `"..."` で厳密に囲み、不要な場合は `"no lettering, no text"` を追加する。
- **透過にならない**: `--transparent` を付け、出力フォーマットを PNG にする（JPEG はアルファチャンネルを持てない）。
- **編集で顔や背景が変わってしまう**: 変更点だけでなく `Keep ... unchanged` で維持する要素を列挙し、一度に大きな変更を詰め込まず段階的に編集する。
- **タイムアウトする**: リモートサーバー（Tailscale 経由・CPU 併用環境等）では生成に数十秒〜数分かかることがあるため、`--timeout 1800`（既定値）を維持し、まずは `--resolution fast` で確認してから高解像度化する。
