# Workflow & Dependency Auditor — User Guide

> Language: **English** | [繁體中文](dep_auditor.zh-Hant.md)

Audits `.github/workflows/*.yml` GitHub Actions versions (including reusable workflows) alongside Python and Node dependency manifests.

## 1. Key Features
- Detects outdated major versions of common GitHub Actions (e.g., `actions/checkout`, `actions/setup-python`, `actions/setup-node`) and warns on unpinned `@main` / `@master` refs.
- Offers one-click safe major version upgrades directly in workflow YAML files.
- Lists Python (`pyproject.toml`, `requirements*.txt`) and Node (`package.json`) dependencies for quick review.
- Export results as Markdown tables or JSON reports.

## 2. CLI & CI Usage
- Fail CI when outdated or risky Action refs are found:
  `python tools/dep_auditor.py --root . --check`
- Export JSON report:
  `python tools/dep_auditor.py --root . --check --json`
