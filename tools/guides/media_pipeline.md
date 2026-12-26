# Media Publish Pipeline

Batch-process images through a unified 3-step publishing pipeline:
1. **Crop & Resize**: optional center aspect crop (`1:1`, `16:9`, `4:3`, `3:2`, `4:5`) and max-dimension downscaling.
2. **Format Optimization**: convert to WebP, PNG, JPEG, or keep original format with configurable quality and lossless mode.
3. **EXIF & Copyright**: strip GPS/camera metadata and optionally inject `Copyright` and `Artist` EXIF tags.

## Built-in Presets
- **SNS Art Publish**: `2048px`, WebP Q88, strip GPS/camera EXIF, output to `_publish/`.
- **Web Optimization**: `1600px`, WebP Q82, strip all EXIF, output to `_web/`.
- **Square Thumbnail**: `640px`, `1:1` center crop, WebP Q80, output to `_thumbs/`.

## Safety
- Files containing the exclusion token (default `_ori`) are automatically skipped.
- When overwrite is enabled, existing destination files are backed up to `.azu-backups/` before replacement.
- Requires `Pillow>=10.0.0` for image execution (dry-run scanning works without Pillow).

## Advanced Workflow & Cross-Tool Integration

- **Floating Selection Bar**: Checking images reveals a bottom quick-action bar to run the pipeline, open the stepper wizard, or clear selection.
- **Stepper Wizard**: Guides you through parameter review, Dry-Run planning, and batch execution.
- **Cross-Tool Handoff Dock**: Hand off selected images and target folders to `webp_converter`, `exif_inspector`, or `image_tool`, and automatically consume incoming handoffs.
