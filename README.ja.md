# <img src="https://raw.githubusercontent.com/AZUSTOCK/azu-workflows/main/assets/favicon.svg" width="35" height="35" align="absmiddle" alt="AzuWorkflows Logo" /> AzuWorkflows

> 言語：[English](README.md) | [繁體中文](README.zh-Hant.md) | **日本語**

`AZUSTOCK` リポジトリおよび任意の外部 GitHub プロジェクト向けに設計された、再利用可能な GitHub Actions ワークフロー、汎用ログ駆動リリース＆バージョン管理エンジン、そして外部依存ゼロのローカル GUI ツールハブです。

![Discord Release Preview](docs/discord-release-preview.svg)

## 導入パスの選択（2 つの独立した使い方）

AzuWorkflows は目的に応じて**どちらか一方のみ**を導入できます：

1. **GitHub Actions のみ（ダウンロード不要）**：リポジトリから `.github/workflows/reusable-*.yml@U0.2.0` を直接参照するだけで利用可能で、クローンやローカル GUI は不要です。標準 SemVer（`v1.2.3`）と Keep a Changelog 形式の `CHANGELOG.md` をお使いの場合、1 コマンドで既存履歴を移行できます：
   ```bash
   azu changelog CHANGELOG.md --prefix v --dry-run
   azu changelog CHANGELOG.md --prefix v
   # ソース環境：python scripts/import_changelog.py CHANGELOG.md --prefix v
   ```
2. **ローカル GUI ハブのみ（PyPI インストール・クローン／CI 設定不要）**：`pipx` や `uv` でグローバル導入し、任意のローカルリポジトリで `azu` を実行するだけで Git・ドキュメント・SEO・画像・ガード系ツールをすぐに使えます：
   ```bash
   pipx install azu-workflows            # または：uv tool install azu-workflows / pip install azu-workflows
   pip install "azu-workflows[media]"    # 任意：WebP 一括変換・EXIF 削除向けに Pillow を追加
   cd /path/to/your-repo
   azu                                   # ローカル Project Hub を起動（最寄りの .git ルートを自動検出）
   azu --root /path/to/repo --no-open    # 対象リポジトリを固定しブラウザ自動起動を抑止
   azu init                              # GitHub Actions ワークフロー設定ウィザードを起動
   azu git --check --json                # 非対話の Git Workbench ステータスチェックを実行
   # インストールなしで試す：uvx azu-workflows
   ```

### CLI コマンド一覧

`azu-workflows` をインストールすると、`azu`・`azu-workflows`・`python -m azu_workflows` のいずれからも同じ統一 CLI を実行できます：

| コマンド | 用途 | 主なオプション・例 |
| :--- | :--- | :--- |
| `azu` / `azu hub` | 現在のリポジトリ向けにローカル Universal Project Hub を起動。 | `--root <dir>`, `--port <port>`, `--no-open` |
| `azu init` | GitHub Actions ワークフロー設定ウィザードを起動（GUI / 非対話 CLI 両対応）。 | `--target <dir> --workflows python_ci,pypi --package-name my_pkg --overwrite`, `--open <tool>` |
| `azu git` | Git Workbench を起動、または非対話チェックを実行。 | `azu git --check --json`, `--root <dir>`, `--port <port>`, `--no-open` |
| `azu docs` | Repo Docs Studio（README / LICENSE 生成・検査）を起動。 | `--root <dir>`, `--host 127.0.0.1`, `--port <port>`, `--no-open` |
| `azu changelog <file>` | 既存の Keep a Changelog 形式 `CHANGELOG.md` を `logs/` にインポート。 | `--logs-dir logs`, `--prefix v`, `--layout {nested,flat}`, `--dry-run`, `--overwrite`, `--include-unreleased` |
| `azu tool <add\|list\|remove>` | `.azuworkflows/hub_config.json` に独自ツールや CLI タスクを登録・一覧・削除。 | `azu tool add my_tool tools/my_tool.py`, `--task --cmd "..."`, `--force`, `--dry-run`, `--json` |
| `azu paths [--json]` | パッケージ・`AZU_HOME` ユーザーデータ・バックアップ・作業ルートパスを表示。 | `azu paths --json` |
| `azu help [command]` / `--help` | 全体ヘルプまたは各サブコマンドのヘルプを表示。 | `azu help init`, `azu git --help` |
| `azu --version`（`-V`） | インストール済みの `azu-workflows` バージョンを表示。 | `azu -V` |

- **その他の CLI 対応ツール（PyPI インストール環境）**：下表で `ハブ / CLI` と表記されたツール（`repo_guard`、`text_inspector`、`link_checker`、`seo_inspector`、`seo_studio`、`svg_auditor`、`dep_auditor`、`webp_converter`、`shared_lib`、`release_bundle`、`launcher_builder`）は `python -m azu_workflows.tools.<モジュール> --help` から直接実行できます（例：`python -m azu_workflows.tools.repo_guard .`、`python -m azu_workflows.tools.text_inspector . --fix`）。
- **環境変数とユーザーデータ（`AZU_HOME`）**：PyPI インストール時は管理リポジトリ一覧・バックアップ・キャッシュを `%LOCALAPPDATA%\azu-workflows`（Windows）、`~/Library/Application Support/azu-workflows`（macOS）、`~/.local/share/azu-workflows`（Linux）に分離保存します。`AZU_HOME`（または `AZU_WORKFLOWS_HOME`）で上書きでき、`azu paths` で確認できます。

## 主な機能

- **ログ駆動 GitHub Releases**：`logs/**/detail.json` から最新の公開バージョン（`U1.0.1.1` など 3〜4 セグメント形式に対応）を自動検出し、下書き（`hidden: true` / `no_track: true`）をスキップしてリトライ保護付きでタグ＆リリースを作成します。
- **スタイル付き Discord Release Embed**：ステータス別カラー配色、プレリリース用スタイル（`prerelease_color`、`skip_prerelease`、`suppress_mention_on_prerelease`）、ロールメンション、汎用作成者解決（`author_mode`: `actor` / `owner` / `custom` / `release`）に対応。
- **Pages ＆ PyPI 自動化**：同時実行競合を防ぐ GitHub Pages デプロイと、ログからの `__version__` 同期・配布物検証を含む PyPI Trusted Publishing（OIDC）。
- **統合ローカル GUI ハブ（Python 3.10+ 標準ライブラリ）**：単一ウィンドウで全ツールを統合し、リアルタイムの日／英／繁中切り替え、保存前 Diff 確認、自動バックアップ、タブ終了時の自動停止を備えています。

## アーキテクチャ概要

| レイヤー | 主なコンポーネント | 役割 |
| :--- | :--- | :--- |
| **CI/CD・リリース** | 12 本の GitHub Actions（`reusable-*.yml`）、`scripts/` | ログ駆動リリース、`CHANGELOG.md` 自動同期、OIDC PyPI、Pages、Wiki、Discord |
| **Python コア ＆ CLI** | `azu_workflows/`、`tools/cli.py`、`tools/paths.py` | 外部依存ゼロの Python 3.10+ CLI、名前空間分離、`AZU_HOME` データ分離 |
| **ローカルツール群** | 21 種の localhost ツール（`hub_server.py`、`git_workbench`、`init_workflow`、`seo_studio` など） | GUI Git/PR 操作、3-Way テンプレートマージ、SEO・EXIF・セキュリティ・リンク・SVG 監査 |
| **共通 UI システム** | `shared_ui*.js`、`diff_ui.js`、`base_ui.css` | Vanilla JS トップレイヤー Portal、検索可能 `.azu-picker`、Diff UI、3 言語即時切替 |

モジュール境界・データフロー・設計判断の詳細は [`docs/ARCHITECTURE.md`](https://github.com/AZUSTOCK/azu-workflows/blob/main/docs/ARCHITECTURE.md) を参照してください。

## 再利用可能ワークフロー

| ワークフロー | 用途 |
| :--- | :--- |
| `.github/workflows/reusable-log-release.yml` | 最新の公開 `logs/` エントリを解決し、GitHub Release と Git タグを作成。 |
| `.github/workflows/reusable-discord-release.yml` | リポジトリ別設定と `author_mode` を用いて Discord Release Embed を送信。 |
| `.github/workflows/reusable-pages-deploy.yml` | 静的サイトをビルド・検証・キャッシュし、GitHub Pages へデプロイ。 |
| `.github/workflows/reusable-pypi-publish.yml` | テスト、`__version__` 同期、sdist/wheel ビルド・検証、PyPI OIDC 公開を実行。 |
| `.github/workflows/reusable-python-ci.yml` | Python 構文チェック、テキスト／文字コード検査、Repo Guard、単体テストを実行。 |
| `.github/workflows/reusable-node-ci.yml` | Node.js 依存関係インストール、ビルド／Lint 検査、テストスイートを実行。 |
| `.github/workflows/reusable-link-check.yml` | Markdown・JSON・HTML 内の外部リンク切れを HTTP ステータス確認付きでスキャン。 |
| `.github/workflows/reusable-wiki-sync.yml` | `docs/` と `README.md` を GitHub Wiki（`.wiki.git`）へ自動同期し、`_Sidebar.md` 生成と相対画像リンク変換を実行。 |

## クイックスタート（GitHub Actions）

リポジトリに `.github/workflows/release.yml` を作成します（`init_workflow.bat` から GUI で生成することも可能です）：

```yaml
name: Release & Discord Notify

on:
  push:
    branches: [main]
    paths: ["logs/**"]
  workflow_dispatch:

permissions:
  contents: write

jobs:
  log-release:
    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-log-release.yml@U0.2.0
    with:
      logs_dir: "logs"
      tag_prefix: "v"

  discord-notify:
    needs: [log-release]
    if: needs.log-release.outputs.created == 'true'
    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-discord-release.yml@U0.2.0
    with:
      tag: ${{ needs.log-release.outputs.tag }}
      author_mode: "actor" # actor | owner | custom | release
      site_url: "https://example.com"
      send: true
    secrets:
      DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}
```

その他のテンプレートは [`examples/`](examples/) に収録されています。

## リリース配布物

各 GitHub Release では **AzuWorkflows** を 4 通りの方法で導入できます：
- **GitHub Actions のみ（ダウンロード不要）**：`uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-*.yml@<tag>` を直接参照。
- **Windows ポータブル版（`azu-workflows-hub-win64-portable-<tag>.zip`）**：組み込み Python 3.12（`runtime/python/`）とローカルツールハブ一式を同梱。解凍後 `azu_hub.bat` をダブルクリックするだけでシステム Python 不要で起動可能。
- **外部ローカルツールバンドル（`azu-workflows-local-tools-<tag>.zip`）**：バージョン付きフォルダ内に事前構成済みのハブ設定、セットアップウィザード、Embed スタジオ、バージョン＆ログスタジオ、EXIF インスペクター、テキスト検査、Repo Guard、画像ツール、WebP 変換、バイリンガルガイドを同梱（内部テストとメンテナー専用ツールは除外）。
- **リリースソース（`Source code (zip)`）**：`.gitattributes` の `export-ignore` により軽量化された Git アーカイブ（除外されたメンテナー用カードは実行時にハブが自動で非表示化）。`tests/` を含む完全なソースが必要な場合は `git clone` をご利用ください。

## ローカルツールハブ

**Python 3.10+** が必要です（コアは標準ライブラリのみ。任意機能は `requirements-optional.txt` を参照）。`azu_hub.bat`（Windows）または `./azu_hub.sh`（macOS/Linux）を起動するか、次を実行してください：

```bash
python tools/init_workflow.py
# または統一 CLI エントリポイントをインストール（pip / pipx 対応）：
pip install -e . && azu init
```

単一の外部リポジトリに固定してプロジェクトハブを起動する場合は `azu --root <project_dir>`（または `python -m azu_workflows.tools.project_hub --root <project_dir>`、ソース環境では `python -m tools.project_hub --root <project_dir>`）を実行します。

| ツール | 起動方法 | 概要 |
| :--- | :--- | :--- |
| **Workflow セットアップウィザード** | `init_workflow.bat` / `.sh` | `.github/workflows/*.yml` を生成・Diff プレビュー・書き込みし、リアルタイム YAML＋Discord プレビュー、**4 ステップ PyPI パッケージ公開ウィザード（OIDC）**、および **3-Way Baseline Sync**（`# azu:custom-start` 保護ブロック、`# azu-workflows: ignore`、Pin／現行基準化）付きで複数リポジトリへ一括同期。 |
| **Discord Embed スタジオ** | `embed_studio.bat` / `.sh` | `scripts/discord_embed_config.json`（ステータス配色、レイアウト、プレリリース規則、既定 `author_mode`）を視覚的に編集。 |
| **バージョン＆ログスタジオ** | `azu_version_log.bat` / `.sh` | 4 タブ作業画面（`ログ`、`追跡`、`Embed スタイル`、`Workflow 設定`）に目次付き Markdown プレビュー、Discord プレビュー、`hidden` 下書き保護を統合。 |
| **Git ワークベンチ** | ハブ / CLI | Git と GitHub CLI（`gh`）を統合：3 モード変更閲覧・ハンク単位復元、ワンクリック全ステージ＆コミット／Pull、ライブ CI ポーリング付き 4 ステップ高速 PR＆マージウィザード、双方向ブランチマージ・ブランチツリー、Tag 同期、`.gitignore`/`.gitattributes` ルール管理、バックアップ付き破棄、内蔵 Git/`gh` ターミナル。 |
| **EXIF インスペクター** | ハブ経由 | 画像フォルダの閲覧・フィルタ、メタデータ確認、作者／著作権タグの一括署名（第三者著作権は自動スキップ）、EXIF 安全削除、バックアップ復元に対応。 |
| **テキスト＆文字コード検査** | ハブ / CLI | テキスト・Markdown・JSON の NUL バイト、UTF-16 混在、U+FFFD 文字化け、BOM、未閉鎖コードブロックを検出しバックアップ付きで自動修復。 |
| **画像トリミング＆リサイズ** | ハブ経由 | ブラウザ完結の完全オフライン画像トリミング、縦横比固定、リサイズ、PNG/JPG/WebP 出力、JSON プリセット入出力に加え、**Favicon / App Icon ワンクリック生成**（`?tab=favicon` → `favicon.ico`・`favicon.svg`・`apple-touch-icon.png`・PWA アイコン・`site.webmanifest`・HTML `<head>` スニペット＆ZIP）に対応。 |
| **メディアパイプライン（Media Pipeline）** | Hub から起動 | EXIF 検査・署名、WebP 一括変換、画像最適化をプリセットで連続実行できるメディア処理パイプライン。 |
| **リポジトリドキュメントスタジオ（Repo Docs Studio）** | ハブ / CLI | 多言語 README と SPDX LICENSE を生成するスタジオ。ビジュアル／生テキスト二刀流編集、非破壊マーカー更新、書き込み前 Diff 確認に対応。 |
| **WebP 一括変換ツール** | ハブ経由 | マルチコアによる PNG/JPG/JPEG → WebP 一括変換。`_ori` 元画像保護、著作権 EXIF 引き継ぎ、上書き前バックアップに対応。 |
| **リポジトリガード** | ハブ / CLI | 追跡中・ローカルファイルからバックアップ、`.env`/鍵、シークレットパターン、大容量ファイル、禁止ファイル名（`*_ori.*`、`*_raw.*`、`*.psd` など）をスキャン。 |
| **共有ライブラリ** | ハブ / CLI | 共通 Python/JS モジュールの閲覧、単体／ZIP ダウンロード、動的ブリッジ（`azu_bridge.py`）、`path_map` ベンダリング、Diff 確認付き複数リポジトリ同期。 |
| **ツール雛形ビルダー** | ハブ経由 | 任意のリポジトリに共通基盤（`tools/_azu_base/`）と最小カスタムツール雛形を自動バージョン追跡付きで生成。 |
| **i18n スタジオ** | ハブ経由 | 全ツールの翻訳マップと正規表現ルールを閲覧・編集し、リアルタイム変換テストや未翻訳 UI 文字列のスキャンを実行。 |
| **SVG アイコンスタジオ** | ハブ / CLI | `svgs.json` アイコンの視覚的閲覧、参照元ファイルの追跡、未使用キー削除、`currentColor` 最適化を実行。 |
| **Meta / OG ＆ SEO インスペクター** | ハブ / CLI | 静的 HTML の OG/Twitter/Canonical タグ、PWA Manifest と Service Worker キャッシュ、`robots.txt` AI 保護、`sitemap.xml` を監査。 |
| **SEO ＆ Sitemap スタジオ** | ハブ / CLI | `sitemap.xml`、`robots.txt`、AI クローラー遮断、メディアインデックス方針、安全ロック規則をデュアルモードで管理（Diff プレビュー・バックアップ復元対応）。 |
| **Workflow ＆ 依存関係監査** | ハブ / CLI | `.github/workflows` の Actions（再利用ワークフロー含む）と Python/Node 依存関係を監査し、メジャー更新をワンクリック適用。 |
| **外部リンクチェッカー** | ハブ / CLI | Markdown・JSON・HTML 内の外部リンクをライブ HTTP ステータス検査付きでスキャンし、個別再試行とレポート出力に対応。 |
| **Windows ランチャー＆PWA ブリッジ** | ハブ / CLI | Windows `csc.exe` で軽量ネイティブ `.exe` ランチャーをビルドし、PWA 起動用 `azu://` プロトコル登録とスクリプトブロック解除を実行。 |
| **Release Bundle スタジオ** | ハブ / CLI | `.release_bundle.json` の収録内容・サイズ確認、`.gitattributes` `export-ignore` 準拠の `git archive`（`zip`/`tar.gz`）実測プレビュー、Full/Slim 切替、ZIP＋統合 `SHA256SUMS.txt` 生成、GitHub Draft Release 作成（`gh` CLI）を実行。 |

> ハブには **追跡プロジェクト＆5 項目レディネスチェック**（`.git`・`.gitignore`・`.github/workflows/`・`README.md`・`LICENSE` と各サブパネルへの直通リンク）、**シナリオガイド＆ツール早見表**（`Ctrl+K` コマンドパレット、サイズ記憶・自動クランプ付きのリサイズ可能なパネル／モーダル、設定のエクスポート／インポート）、右上のプロジェクト切替に連動する **ビルド＆検証タスク** と **ビジュアル単体テストランナー**（リポジトリ別の状態分離、リアルタイム進捗ストリーミング、Master-Detail 分割、KPI フィルタ、個別再実行）、**フルワークベンチ展開**（テストランナー・CLI コンソール・GitHub Actions CI パネル共通、`Esc` で終了）、失敗した GitHub Actions 実行のワンクリック **失敗を再実行（Rerun Failed）**（`gh` CLI）、およびバックアップ管理の **ローカルバックアップ復元** と **30 日超のバックアップ削除（Prune Backups >30d）** も搭載されています。

ショートカットや詳細な使い方は [Local Tools Guide (EN)](tools/GUIDE.md) | [本機工具指南 (繁體中文)](tools/GUIDE.zh-Hant.md) をご覧ください。

## テスト実行

```bash
python -m tests.run_tests
```

## プライバシーとアクセス方針

- **ローカル専用 Web ツール＆テレメトリゼロ**：すべてのローカルスタジオ／ハブサーバーは `127.0.0.1` のみにバインドし、クロスオリジン／クロスサイトの `POST` リクエスト（`Host` / `Origin` / `Sec-Fetch-Site` 検証）を拒否します。利用統計の収集・送信は一切行いません。
- **ローカル状態とバックアップ**：環境固有パス（`tools/.managed_repos.json`）や書き込み前バックアップ（`.azu-backups/`、`tools/.backups/`）は `.gitignore` により除外され、Git で追跡されません。Embed Studio のテスト用 Webhook URL はブラウザの `sessionStorage` のみに保持（タブを閉じると消去）され、設定エクスポートにも含まれません。
- **最小権限 CI/CD とシークレット**：GitHub Actions ワークフローは既定で `contents: read`・`persist-credentials: false` とし、リリース／デプロイジョブのみ `contents: write`、`pages: write`、`id-token: write` を付与します。クロスリポジトリ通知用の `MAIN_PAGE_DISPATCH_TOKEN` には、対象リポジトリの `Contents: Read and write` のみを許可した Fine-grained PAT の使用を推奨します。
- **任意機能 GitHub CLI（`gh`）サインイン**：ローカルハブのウィザードからサインインする場合は公式の `gh auth login --web` OAuth デバイスフローを呼び出し、認証情報は `gh` と OS の資格情報ストア（Windows 資格情報マネージャー / macOS キーチェーン）のみが管理します。AzuWorkflows が GitHub のパスワードや OAuth トークンを読み取り・保存・送信することはなく、操作を実行したときのみ GitHub へ問い合わせます（いつでも `gh auth logout` で取り消せます）。

## ライセンス

[MIT License](LICENSE) の下で公開されています。

### サードパーティ謝辞

- **[CodeMirror 6](https://codemirror.net/) & [Lezer](https://lezer.codemirror.net/)**（MIT License, Copyright (C) Marijn Haverbeke and contributors）— `scripts/version_log_studio/assets/cm6_md_editor.min.js` にオフライン同梱され、Markdown 構文ハイライトと折り返しインデントを提供。
- **[Pillow](https://python-pillow.org/)**（MIT-CMU License）— WebP 一括変換および EXIF 削除用の任意 Python 画像処理バックエンド（`requirements-optional.txt`）。
- **[packaging](https://packaging.pypa.io/)**（Apache-2.0 / BSD-2-Clause License）— 任意の Python PEP 440 バージョン比較ユーティリティ。
