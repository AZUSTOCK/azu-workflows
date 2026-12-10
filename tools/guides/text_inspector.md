# Text & Encoding Inspector — User Guide

> Language: **English** | [繁體中文](text_inspector.zh-Hant.md)

Scans text, code, Markdown, and JSON files for encoding corruption and structural issues before committing.

## 1. Checks Performed
- **Encoding Issues**: NUL bytes, UTF-16 mixups, `U+FFFD` replacement characters, UTF-8 BOM, and invisible zero-width characters.
- **Structure & Links**: Invalid JSON syntax, broken local Markdown links, and unclosed code fences.

## 2. Safe Fixes & CLI
- Automatic backups are created before applying any fix.
- CLI usage: `python -m tools.text_inspector <dir> [--fix]`.
