# Image Crop & Resize Tool — User Guide

> Language: **English** | [繁體中文](image_tool.zh-Hant.md)

Fully offline, browser-based image cropping, resizing, format conversion, and Favicon / App Icon packaging tool — files never leave your machine.

## 1. Core Features
- **Drag & Drop Import**: Supports PNG, JPEG, WebP, SVG (high-DPI rasterization while preserving original vector source), GIF, BMP, and AVIF.
- **Crop & Resize Pipeline**: Supports freeform crop, locked aspect ratios, exact pixel dimensions, and boundary padding/clamping.
- **Export & Presets**: Export to PNG, JPEG, or WebP with adjustable quality, and save/load crop presets as JSON.
- **Favicon / App Icon One-Click Packager (`Favicon` tab / `?tab=favicon`)**: Generates multi-size `favicon.ico` (16/32/48 px), `favicon.svg` (when source is SVG), `favicon-32x32.png`, `apple-touch-icon.png` (180×180 with optional opaque background for iOS), PWA `icon-192.png` + `icon-512.png`, `site.webmanifest`, and copyable HTML `<head>` tags bundled into a single offline `favicon-bundle.zip`.

## 2. Standalone Launch
- Launch from Hub or run `python -m tools.image_tool`.
