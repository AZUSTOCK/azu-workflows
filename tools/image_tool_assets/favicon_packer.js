'use strict';

/* ============================================================================
 * Pure-JS Favicon / App Icon Binary & Metadata Packer (Zero Dependencies)
 * - Multi-size PNG-in-ICO encoder (16 / 32 / 48 / ...)
 * - Standard Store ZIP archive builder with IEEE CRC-32 & UTF-8 filenames
 * - site.webmanifest & HTML <head> snippet builders
 * - SVG root dimension parser for crisp high-DPI canvas rasterization
 * ========================================================================== */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.AzuFaviconPacker = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function () {
  const PNG_SIG = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
  const utf8Encoder = new TextEncoder();

  let _crcTable = null;
  function getCrcTable() {
    if (_crcTable) return _crcTable;
    const table = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      let c = n;
      for (let k = 0; k < 8; k++) {
        c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
      }
      table[n] = c >>> 0;
    }
    _crcTable = table;
    return table;
  }

  function crc32(bytes) {
    const u8 = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    const table = getCrcTable();
    let crc = 0xffffffff;
    for (let i = 0; i < u8.length; i++) {
      crc = table[(crc ^ u8[i]) & 0xff] ^ (crc >>> 8);
    }
    return (crc ^ 0xffffffff) >>> 0;
  }

  function encodeUtf8(str) {
    return utf8Encoder.encode(String(str));
  }

  function isPngBytes(u8) {
    if (!u8 || u8.length < 8) return false;
    for (let i = 0; i < 8; i++) {
      if (u8[i] !== PNG_SIG[i]) return false;
    }
    return true;
  }

  /**
   * Build a multi-size .ico binary using modern PNG-in-ICO entries.
   * @param {Array<{size: number, png: Uint8Array}>} items
   * @returns {Uint8Array}
   */
  function encodeIcoFromPngs(items) {
    if (!Array.isArray(items) || items.length === 0) {
      throw new Error('encodeIcoFromPngs requires at least one PNG entry.');
    }
    const normalized = items.map(it => {
      const size = Number(it && it.size);
      const png = it && it.png instanceof Uint8Array ? it.png : new Uint8Array(it && it.png ? it.png : 0);
      if (!Number.isInteger(size) || size < 1 || size > 256) {
        throw new Error(`Invalid ICO icon size: ${size}`);
      }
      if (!isPngBytes(png)) {
        throw new Error(`ICO entry for ${size}px is not a valid PNG payload.`);
      }
      return { size, png };
    });

    const headerSize = 6;
    const dirSize = normalized.length * 16;
    let totalBytes = headerSize + dirSize;
    for (const it of normalized) totalBytes += it.png.length;

    const out = new Uint8Array(totalBytes);
    const view = new DataView(out.buffer);

    // ICONDIR (6 bytes)
    view.setUint16(0, 0, true); // idReserved
    view.setUint16(2, 1, true); // idType (1 = ICO)
    view.setUint16(4, normalized.length, true); // idCount

    let dataOffset = headerSize + dirSize;
    for (let i = 0; i < normalized.length; i++) {
      const { size, png } = normalized[i];
      const base = headerSize + i * 16;
      const dim = size === 256 ? 0 : size;
      out[base] = dim;       // bWidth
      out[base + 1] = dim;   // bHeight
      out[base + 2] = 0;     // bColorCount
      out[base + 3] = 0;     // bReserved
      view.setUint16(base + 4, 1, true);            // wPlanes
      view.setUint16(base + 6, 32, true);           // wBitCount (RGBA)
      view.setUint32(base + 8, png.length, true);   // dwBytesInRes
      view.setUint32(base + 12, dataOffset, true);  // dwImageOffset

      out.set(png, dataOffset);
      dataOffset += png.length;
    }
    return out;
  }

  function dosDateTime(dateObj) {
    const d = dateObj instanceof Date && !Number.isNaN(dateObj.getTime()) ? dateObj : new Date();
    const year = Math.max(1980, Math.min(2107, d.getFullYear()));
    const dosTime = ((d.getHours() & 0x1f) << 11) | ((d.getMinutes() & 0x3f) << 5) | ((d.getSeconds() >> 1) & 0x1f);
    const dosDate = (((year - 1980) & 0x7f) << 9) | (((d.getMonth() + 1) & 0x0f) << 5) | (d.getDate() & 0x1f);
    return { dosTime, dosDate };
  }

  function writeCommonZipFields(view, offset, p, dosTime, dosDate) {
    view.setUint16(offset, 20, true);                    // Version needed (2.0)
    view.setUint16(offset + 2, 0x0800, true);            // General purpose flag (UTF-8)
    view.setUint16(offset + 4, 0, true);                 // Compression method (0 = Store)
    view.setUint16(offset + 6, dosTime, true);           // Last mod time
    view.setUint16(offset + 8, dosDate, true);           // Last mod date
    view.setUint32(offset + 10, p.crc, true);            // CRC-32
    view.setUint32(offset + 14, p.dataBytes.length, true); // Compressed size
    view.setUint32(offset + 18, p.dataBytes.length, true); // Uncompressed size
    view.setUint16(offset + 22, p.nameBytes.length, true); // File name length
    view.setUint16(offset + 24, 0, true);                // Extra field length
  }

  /**
   * Build a standard Store (method 0) ZIP archive with CRC-32 & UTF-8 filenames.
   * @param {Array<{name: string, data: Uint8Array|string}>} entries
   * @param {Date} [mtime]
   * @returns {Uint8Array}
   */
  function buildStoreZip(entries, mtime) {
    if (!Array.isArray(entries) || entries.length === 0) {
      throw new Error('buildStoreZip requires at least one entry.');
    }
    const { dosTime, dosDate } = dosDateTime(mtime);
    const prepared = entries.map(entry => {
      const cleanName = String(entry.name || '').replace(/^\/+/, '').replace(/\\/g, '/');
      if (!cleanName) throw new Error('ZIP entry name cannot be empty.');
      const nameBytes = encodeUtf8(cleanName);
      const dataBytes = entry.data instanceof Uint8Array
        ? entry.data
        : (typeof entry.data === 'string' ? encodeUtf8(entry.data) : new Uint8Array(entry.data || 0));
      return {
        nameBytes,
        dataBytes,
        crc: crc32(dataBytes),
        offset: 0
      };
    });

    let localTotal = 0;
    let centralTotal = 0;
    for (const p of prepared) {
      p.offset = localTotal;
      localTotal += 30 + p.nameBytes.length + p.dataBytes.length;
      centralTotal += 46 + p.nameBytes.length;
    }
    const eocdSize = 22;
    const out = new Uint8Array(localTotal + centralTotal + eocdSize);
    const view = new DataView(out.buffer);

    // 1. Local File Headers + File Data
    let pos = 0;
    for (const p of prepared) {
      view.setUint32(pos, 0x04034b50, true);
      writeCommonZipFields(view, pos + 4, p, dosTime, dosDate);
      out.set(p.nameBytes, pos + 30);
      pos += 30 + p.nameBytes.length;
      out.set(p.dataBytes, pos);
      pos += p.dataBytes.length;
    }

    // 2. Central Directory Headers
    const centralStart = pos;
    for (const p of prepared) {
      view.setUint32(pos, 0x02014b50, true);
      view.setUint16(pos + 4, 20, true); // Version made by
      writeCommonZipFields(view, pos + 6, p, dosTime, dosDate);
      view.setUint16(pos + 32, 0, true);        // Comment length
      view.setUint16(pos + 34, 0, true);        // Disk number start
      view.setUint16(pos + 36, 0, true);        // Internal attrs
      view.setUint32(pos + 38, 0, true);        // External attrs
      view.setUint32(pos + 42, p.offset, true); // Relative offset of local header
      out.set(p.nameBytes, pos + 46);
      pos += 46 + p.nameBytes.length;
    }

    // 3. End of Central Directory Record (EOCD)
    view.setUint32(pos, 0x06054b50, true);
    view.setUint16(pos + 4, 0, true);
    view.setUint16(pos + 6, 0, true);
    view.setUint16(pos + 8, prepared.length, true);
    view.setUint16(pos + 10, prepared.length, true);
    view.setUint32(pos + 12, centralTotal, true);
    view.setUint32(pos + 16, centralStart, true);
    view.setUint16(pos + 20, 0, true);

    return out;
  }

  function normalizeBasePath(raw) {
    const s = String(raw == null ? '/' : raw).trim();
    if (!s || s === '/') return '/';
    return s.endsWith('/') ? s : `${s}/`;
  }

  function escapeAttr(val) {
    return String(val == null ? '' : val)
      .replace(/&/g, '&amp;')
      .replace(/"/g, '&quot;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  function buildWebManifest(opts) {
    const o = opts || {};
    const base = normalizeBasePath(o.basePath);
    const name = String(o.appName || '').trim() || 'My Site';
    const shortName = String(o.shortName || '').trim() || name;
    const themeColor = String(o.themeColor || '#0f172a').trim();
    const bgColor = String(o.bgColor || themeColor || '#0f172a').trim();
    const icons = [];
    if (o.includePwa !== false) {
      icons.push({ src: `${base}icon-192.png`, sizes: '192x192', type: 'image/png' });
      icons.push({ src: `${base}icon-512.png`, sizes: '512x512', type: 'image/png' });
    }
    return JSON.stringify(
      {
        name,
        short_name: shortName,
        icons,
        theme_color: themeColor,
        background_color: bgColor,
        display: 'standalone'
      },
      null,
      2
    ) + '\n';
  }

  function buildFaviconHeadSnippet(opts) {
    const o = opts || {};
    const base = escapeAttr(normalizeBasePath(o.basePath));
    const lines = [];
    if (o.includeIco !== false) {
      lines.push(`<link rel="icon" href="${base}favicon.ico" sizes="any">`);
    }
    if (o.includeSvg) {
      lines.push(`<link rel="icon" href="${base}favicon.svg" type="image/svg+xml">`);
    }
    if (o.includePng32) {
      lines.push(`<link rel="icon" type="image/png" sizes="32x32" href="${base}favicon-32x32.png">`);
    }
    if (o.includeApple !== false) {
      lines.push(`<link rel="apple-touch-icon" sizes="180x180" href="${base}apple-touch-icon.png">`);
    }
    if (o.includeManifest !== false) {
      lines.push(`<link rel="manifest" href="${base}site.webmanifest">`);
    }
    const themeColor = String(o.themeColor || '').trim();
    if (themeColor) {
      lines.push(`<meta name="theme-color" content="${escapeAttr(themeColor)}">`);
    }
    return lines.join('\n') + (lines.length ? '\n' : '');
  }

  /**
   * Parse root <svg> viewBox / width / height and compute crisp raster target size.
   * Ensures small vector viewBoxes (e.g. 24x24, 32x32) rasterize cleanly at >= minLongEdge.
   */
  function parseSvgDimensions(svgText, minLongEdge = 1024, maxSide = 4096) {
    const tagMatch = String(svgText || '').match(/<svg\b[^>]*>/i);
    let w = 0;
    let h = 0;
    if (tagMatch) {
      const tag = tagMatch[0];
      const vbMatch = tag.match(/\bviewBox\s*=\s*["']([^"']+)["']/i);
      if (vbMatch) {
        const parts = vbMatch[1].trim().split(/[\s,]+/).map(Number);
        if (parts.length === 4 && parts[2] > 0 && parts[3] > 0 && Number.isFinite(parts[2]) && Number.isFinite(parts[3])) {
          w = parts[2];
          h = parts[3];
        }
      }
      if (!w || !h) {
        const wm = tag.match(/\bwidth\s*=\s*["']\s*([0-9.]+)(?:px)?\s*["']/i);
        const hm = tag.match(/\bheight\s*=\s*["']\s*([0-9.]+)(?:px)?\s*["']/i);
        if (wm && hm) {
          const pw = Number(wm[1]);
          const ph = Number(hm[1]);
          if (pw > 0 && ph > 0) {
            w = pw;
            h = ph;
          }
        }
      }
    }
    if (!w || !h) {
      return { width: minLongEdge, height: minLongEdge };
    }
    const longEdge = Math.max(w, h);
    let scale = 1;
    if (longEdge < minLongEdge) {
      scale = minLongEdge / longEdge;
    } else if (longEdge > maxSide) {
      scale = maxSide / longEdge;
    }
    return {
      width: Math.max(1, Math.round(w * scale)),
      height: Math.max(1, Math.round(h * scale))
    };
  }

  return {
    crc32,
    encodeIcoFromPngs,
    buildStoreZip,
    normalizeBasePath,
    buildWebManifest,
    buildFaviconHeadSnippet,
    parseSvgDimensions
  };
});
