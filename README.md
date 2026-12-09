# Agent Skills for App Development

アプリ開発のために作成した自作 [Agent Skills](https://agentskills.io) を管理・公開するリポジトリです。
[skills CLI](https://github.com/vercel-labs/skills)（`npx skills`）でインストールできます。

## 収録スキル

| スキル | 内容 |
| --- | --- |
| [adr](skills/adr/SKILL.md) | 技術的な意思決定を会話で整理し、ADR として `docs/decisions/` に記録する |
| [dataset-crawler](skills/dataset-crawler/SKILL.md) | Web サイトを自律的・定期的にクロールし、物件・求人・株価などを承認済みスキーマの CSV データベースとして蓄積する。中断・再開、判断ログとレビュー、生データからの作り直しに対応 |
| [qwen-image-2-1](skills/qwen-image-2-1/SKILL.md) | OpenAI 互換 API 経由で Qwen-Image-2.1 の画像生成・編集・透過 PNG（RGBA）出力を行う。公式推奨のプロンプト設計と標準ライブラリのみの呼び出しスクリプトを同梱 |
| [ui-ux-driven-development](skills/ui-ux-driven-development/SKILL.md) | モックで動くUIを先に作って触ってもらい、その実感からロジック仕様とバックエンドを決める開発ワークフロー。技術的な判断は adr スキルと同じ規約で ADR に記録する。指示すれば、承認と提案への回答を別セッションのエージェントに任せられる |

## インストール

Node.js 22.20 以上が必要です。Claude Code・Codex・Cursor など、skills CLI が対応するエージェントに入れられます。

```bash
# 収録スキルの一覧を見る
npx skills add doraemon-python/agent-skills --list

# 選んでインストール（対話形式でスキルとエージェントを選ぶ）
npx skills add doraemon-python/agent-skills

# スキルを指定して Claude Code の全プロジェクト共通（~/.claude/skills）に入れる
npx skills add doraemon-python/agent-skills --skill <skill-name> -a claude-code -g

# 更新・削除
npx skills update
npx skills remove <skill-name>
```

`-g` を付けないと、カレントのプロジェクト（`.claude/skills/` など）にインストールされます。

## リポジトリ構成

```text
.
├── skills/                           # 公開するスキル（1 フォルダ = 1 スキル）
│   └── <skill-name>/
│       ├── SKILL.md                  # 必須: frontmatter + 手順
│       ├── references/               # 任意: 必要時だけ読ませる詳細資料
│       ├── scripts/                  # 任意: スキルから実行するスクリプト
│       └── assets/                   # 任意: テンプレートや画像などの素材
├── template/                         # 新規スキルのひな形（SKILL.md.tmpl。スキルとして検出されない名前）
├── scripts/
│   ├── new_skill.py                  # ひな形からスキルを作成
│   ├── remove_skill.py               # スキルを削除
│   └── validate_skills.py            # frontmatter・リンク切れ・秘密情報のチェック
├── docs/authoring-guide.md           # スキルの書き方ガイド
└── .github/                          # CI（検証）、Issue / PR テンプレート
```

`npx skills` は `skills/<name>/SKILL.md` を自動で見つけるので、スキルを置いて push すればそのまま公開されます。

## スキルの開発フロー

```bash
# 1. ひな形から作成（デフォルトでは skills/<name>/SKILL.md だけが作られる）
python3 scripts/new_skill.py my-new-skill

#    必要なフォルダはオプションで追加する（組み合わせ可）
#    -r / --references  references/  必要なときだけ読ませる詳細資料
#    -s / --scripts     scripts/     スキルから実行するスクリプト
#    -a / --assets      assets/      テンプレートや画像などの素材
python3 scripts/new_skill.py my-new-skill -r -s

# 2. SKILL.md を編集（書き方は docs/authoring-guide.md）

# 3. 検証
python3 scripts/validate_skills.py

# 4. push 前に、ローカルのリポジトリから Claude Code に入れて試す
#    （インストール時点の内容がコピーされるので、編集したら再実行する）
npx skills add . --skill my-new-skill -a claude-code -g -y
```

スキルを削除するときは次のコマンドを使います（削除するファイルを表示して確認を取ります。`-y` で確認を省略）。

```bash
python3 scripts/remove_skill.py my-new-skill
```

main への push と PR では GitHub Actions が `validate_skills.py` を実行します。

## ライセンス

[MIT](LICENSE)
