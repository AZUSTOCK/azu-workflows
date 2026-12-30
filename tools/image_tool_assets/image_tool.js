'use strict';

/* ============================================================================
 * 1. CONFIG & STATE
 * ========================================================================== */
const $ = id => document.getElementById(id);

const CONFIG = {
  MAX_SIDE: 16384,
  MAX_PIXELS: 32000000,
  MAX_BYTES: 50 * 1024 * 1024,
  THEME_KEY: 'image_tool_theme',
  TABS: {
    image:  { step: '01', get title() { return azuT('img.load_image', '圖片載入'); },   pane: 'pane-image'  },
    crop:   { step: '02', get title() { return azuT('img.crop_region', '裁切範圍'); },   pane: 'pane-crop'   },
    resize: { step: '03', get title() { return azuT('img.output_resize', '輸出尺寸縮放'); }, pane: 'pane-resize' },
    io:     { step: '04', get title() { return azuT('img.import_export', '匯入 / 匯出'); }, pane: 'pane-io'     },
    favicon:{ step: '05', title: 'Favicon / App Icon', pane: 'pane-favicon' }
  },
  RESIZE_HINTS: {
    get proportional() { return azuT('img.editing_either_side_recalculates_the', '修改任一邊，另一邊會依裁切區比例自動計算；像素四捨五入。'); },
    get contain() { return azuT('img.scales_proportionally_to_fit_inside', '等比例縮放到指定畫布內，完整保留畫面，多出區域填入透明或背景色。'); },
    get cover() { return azuT('img.scales_proportionally_to_fill_target', '等比例縮放以填滿指定畫布，超出範圍的部分由中央裁切。'); },
    get stretch() { return azuT('img.stretches_image_to_exact_w_h_distort', '將畫面拉伸至指定長寬；比例不同時內容會變形。'); }}
};

const State = {
  source: null,
  name: '',
  isSvg: false,
  svgText: '',
  lastValidCrop: null,
  loading: false,
  exporting: false,
  revision: 0,
  fit: true,
  zoom: 1,
  ratio: 1,
  drag: null,
  frame: 0,
  activeTab: 'image',
  leftCollapsed: false,
  rightCollapsed: false
};

function setStatus(text, error = false) {
  $('status').textContent = text;
  $('status').classList.toggle('error', error);
}

function readNumber(id, label) {
  const raw = $(id).value.trim();
  const value = Number(raw);
  if (!raw || !Number.isFinite(value)) throw Error(azuT('img.please_enter_a_valid', { p1: label }, '請輸入有效的{p1}。'));
  return value;
}

function downloadBlob(blob, filename, revokeMs = 30000) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), revokeMs);
}

function createHiResCanvas(width, height, errMsg) {
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, width);
  canvas.height = Math.max(1, height);
  const ctx = canvas.getContext('2d');
  if (!ctx) throw Error(errMsg || azuT('img.unable_to_create_icon_output_canvas', '無法建立圖示輸出畫布。'));
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';
  return { canvas, ctx };
}

function disposeCanvas(canvas) {
  if (canvas) {
    canvas.width = 1;
    canvas.height = 1;
  }
}

/* ============================================================================
 * 2. THEME MODULE
 * ========================================================================== */
const ThemeModule = {
  syncBtn(theme) {
    const next = theme === 'light' ? 'light' : 'dark';
    $('theme-toggle').textContent = next === 'dark' ? azuT('common.status.light_mode', '淺色模式') : azuT('img.dark_mode', '深色模式');
  },
  apply(theme, broadcast = true) {
    const next = theme === 'light' ? 'light' : 'dark';
    if (window.azuTheme) window.azuTheme.set(next, broadcast); else document.documentElement.setAttribute('data-theme', next);
    this.syncBtn(next);
    try { localStorage.setItem(CONFIG.THEME_KEY, next); } catch {}
  },
  init() {
    const booted = document.documentElement.getAttribute('data-theme');
    let saved = (booted === 'light' || booted === 'dark') ? booted : '';
    if (!saved) {
      try { saved = localStorage.getItem('azu-theme') || localStorage.getItem('azu-tool-theme') || localStorage.getItem(CONFIG.THEME_KEY) || 'dark'; } catch { saved = 'dark'; }
    }
    this.apply(saved, false);
    $('theme-toggle').addEventListener('click', () => {
      const cur = document.documentElement.getAttribute('data-theme');
      this.apply(cur === 'dark' ? 'light' : 'dark', true);
    });
    window.addEventListener('message', (e) => {
      if (e.data && (e.data.type === 'azu-theme' || e.data.type === 'azu-tool-theme') && e.data.theme) {
        const next = e.data.theme === 'light' ? 'light' : 'dark';
        this.syncBtn(next);
        try { localStorage.setItem(CONFIG.THEME_KEY, next); } catch {}
      }
    });
  }
};

/* ============================================================================
 * 3. PANEL ROUTER & LAYOUT MODULE
 * ========================================================================== */
const PanelRouter = {
  selectTab(tabKey, toggleCollapseIfActive = false) {
    const info = CONFIG.TABS[tabKey];
    if (!info) return;
    if (toggleCollapseIfActive && State.activeTab === tabKey && !State.leftCollapsed) {
      this.setLeftCollapsed(true);
      return;
    }
    State.activeTab = tabKey;
    if (State.leftCollapsed) this.setLeftCollapsed(false);
    $('panel-step').textContent = info.step;
    $('panel-title').textContent = info.title;
    for (const [key, cfg] of Object.entries(CONFIG.TABS)) {
      $(cfg.pane).hidden = key !== tabKey;
    }
    for (const btn of document.querySelectorAll('.tool-tab')) {
      btn.classList.toggle('active', btn.dataset.tab === tabKey && !State.leftCollapsed);
    }
    if (tabKey === 'favicon' && State.source) App.schedule();
  },
  setLeftCollapsed(collapsed) {
    State.leftCollapsed = collapsed;
    $('workspace').classList.toggle('left-collapsed', collapsed);
    $('toggle-left').classList.toggle('active', !collapsed);
    for (const btn of document.querySelectorAll('.tool-tab')) {
      btn.classList.toggle('active', btn.dataset.tab === State.activeTab && !collapsed);
    }
    App.schedule();
  },
  setRightCollapsed(collapsed) {
    State.rightCollapsed = collapsed;
    $('workspace').classList.toggle('right-collapsed', collapsed);
    $('toggle-right').classList.toggle('active', !collapsed);
    App.schedule();
  },
  syncDots() {
    $('dot-crop').classList.toggle('on', $('crop-enabled').checked);
    $('dot-resize').classList.toggle('on', $('resize-enabled').checked);
  },
  init() {
    for (const btn of document.querySelectorAll('.tool-tab')) {
      btn.addEventListener('click', () => this.selectTab(btn.dataset.tab, true));
    }
    $('toggle-left').addEventListener('click', () => this.setLeftCollapsed(!State.leftCollapsed));
    $('collapse-left').addEventListener('click', () => this.setLeftCollapsed(true));
    $('toggle-right').addEventListener('click', () => this.setRightCollapsed(!State.rightCollapsed));
    $('collapse-right').addEventListener('click', () => this.setRightCollapsed(true));
    $('quick-go-crop').addEventListener('click', () => this.selectTab('crop'));
    $('quick-go-resize').addEventListener('click', () => this.selectTab('resize'));
    if ($('quick-go-favicon')) $('quick-go-favicon').addEventListener('click', () => this.selectTab('favicon'));
    let initialTab = 'image';
    try {
      const qTab = new URLSearchParams(window.location.search).get('tab');
      if (qTab && CONFIG.TABS[qTab]) initialTab = qTab;
    } catch {}
    this.selectTab(initialTab);
  }
};

/* ============================================================================
 * 4. IMAGE PIPELINE (PURE GEOMETRY + CANVAS RENDERING)
 * ========================================================================== */
const Pipeline = {
  computeCropSpec() {
    const sw = State.source ? State.source.width : 0;
    const sh = State.source ? State.source.height : 0;
    if (!$('crop-enabled').checked) {
      return { enabled: false, x: 0, y: 0, w: sw, h: sh, cx: sw / 2, cy: sh / 2, outside: false };
    }
    const w = readNumber('cw', azuT('img.crop_width', '裁切寬度'));
    const h = readNumber('ch', azuT('img.crop_height', '裁切高度'));
    const cx = readNumber('cx', azuT('img.center_x', '中心 X'));
    const cy = readNumber('cy', azuT('img.center_y', '中心 Y'));
    if (!Number.isInteger(w) || !Number.isInteger(h) || w < 1 || h < 1) {
      throw Error(azuT('img.crop_width_and_height_must_be_positi', '裁切寬高須為大於 0 的整數。'));
    }
    if (w > CONFIG.MAX_SIDE || h > CONFIG.MAX_SIDE || w * h > CONFIG.MAX_PIXELS) {
      throw Error(azuT('img.crop_region_too_large_max_16_384_px', '裁切區太大：單邊最多 16,384 px，總像素最多 3,200 萬。'));
    }
    if (Math.abs(cx) > 1000000 || Math.abs(cy) > 1000000) {
      throw Error(azuT('img.center_coordinates_must_be_between_1', '中心座標須介於 −1,000,000 與 1,000,000。'));
    }
    let x = Math.round(cx - w / 2);
    let y = Math.round(cy - h / 2);
    if (State.source && $('boundary').value === 'clamp') {
      if (w > sw || h > sh) {
        throw Error(azuT('img.crop_region_is_larger_than_the_image', '裁切區比原圖大，無法移回圖內。請縮小裁切區，或改為「超出部分留白」。'));
      }
      x = Math.max(0, Math.min(sw - w, x));
      y = Math.max(0, Math.min(sh - h, y));
    }
    const outside = !!State.source && (x < 0 || y < 0 || x + w > sw || y + h > sh);
    return { enabled: true, x, y, w, h, cx: x + w / 2, cy: y + h / 2, outside };
  },

  computeResizeSpec(crop) {
    if (!$('resize-enabled').checked) {
      return { enabled: false, w: crop.w, h: crop.h, mode: 'proportional', smooth: true, scaleText: '100.0%' };
    }
    const w = readNumber('rw', azuT('img.output_width', '輸出寬度'));
    const h = readNumber('rh', azuT('img.output_height', '輸出高度'));
    if (!Number.isInteger(w) || !Number.isInteger(h) || w < 1 || h < 1) {
      throw Error(azuT('img.output_width_and_height_must_be_posi', '輸出寬高須為大於 0 的整數。'));
    }
    if (w > CONFIG.MAX_SIDE || h > CONFIG.MAX_SIDE || w * h > CONFIG.MAX_PIXELS) {
      throw Error(azuT('img.output_size_too_large_max_16_384_px', '輸出尺寸過大：單邊最多 16,384 px，總像素最多 3,200 萬。'));
    }
    const mode = $('resize-mode').value;
    const rx = crop.w > 0 ? w / crop.w : 1;
    const ry = crop.h > 0 ? h / crop.h : 1;
    const scale = mode === 'contain' ? Math.min(rx, ry) : mode === 'cover' ? Math.max(rx, ry) : rx;
    const scaleText = mode === 'stretch'
      ? `${(rx * 100).toFixed(1)}% / ${(ry * 100).toFixed(1)}%`
      : `${(scale * 100).toFixed(1)}%`;
    return { enabled: true, w, h, mode, smooth: $('sampling').value === 'smooth', scaleText };
  },

  intersection(spec, sw, sh) {
    const x = Math.max(0, spec.x);
    const y = Math.max(0, spec.y);
    const w = Math.max(0, Math.min(sw, spec.x + spec.w) - x);
    const h = Math.max(0, Math.min(sh, spec.y + spec.h) - y);
    return { x, y, w, h, dx: x - spec.x, dy: y - spec.y };
  },

  resizeGeometry(sw, sh, dw, dh, mode) {
    let sx = 0, sy = 0, cw = sw, ch = sh, dx = 0, dy = 0, rw = dw, rh = dh;
    if (mode === 'contain') {
      const s = Math.min(dw / sw, dh / sh);
      rw = sw * s; rh = sh * s;
      dx = (dw - rw) / 2; dy = (dh - rh) / 2;
    } else if (mode === 'cover') {
      const s = Math.max(dw / sw, dh / sh);
      cw = dw / s; ch = dh / s;
      sx = (sw - cw) / 2; sy = (sh - ch) / 2;
    }
    return { sx, sy, cw, ch, dx, dy, rw, rh };
  },

  outputOptions() {
    return {
      transparent: $('transparent').checked && $('format').value !== 'jpeg',
      background: $('background').value,
      format: $('format').value,
      quality: Number($('quality').value) / 100
    };
  },

  paint(canvas, crop, resize, opts, preview = false) {
    const factor = preview ? Math.min(1, 720 / resize.w, 480 / resize.h) : 1;
    canvas.width = Math.max(1, Math.round(resize.w * factor));
    canvas.height = Math.max(1, Math.round(resize.h * factor));
    const ctx = canvas.getContext('2d');
    if (!ctx) throw Error(azuT('img.failed_to_create_canvas_reduce_dimen', '無法建立畫布，請縮小尺寸或改用另一個瀏覽器。'));
    ctx.imageSmoothingEnabled = preview ? (resize.enabled ? resize.smooth : true) : resize.smooth;
    ctx.imageSmoothingQuality = 'high';

    if (!opts.transparent) {
      ctx.fillStyle = opts.background;
      ctx.fillRect(0, 0, canvas.width, canvas.height);
    }

    const r = this.intersection(crop, State.source.width, State.source.height);
    const fx = canvas.width / resize.w;
    const fy = canvas.height / resize.h;

    if (!resize.enabled) {
      if (r.w > 0 && r.h > 0) {
        ctx.drawImage(State.source, r.x, r.y, r.w, r.h, r.dx * fx, r.dy * fy, r.w * fx, r.h * fy);
      }
      return r;
    }

    const g = this.resizeGeometry(crop.w, crop.h, resize.w, resize.h, resize.mode);
    if (!crop.outside) {
      ctx.drawImage(
        State.source,
        crop.x + g.sx, crop.y + g.sy, g.cw, g.ch,
        g.dx * fx, g.dy * fy, g.rw * fx, g.rh * fy
      );
      return r;
    }

    const tmpFactor = preview ? Math.min(1, 1200 / crop.w, 1200 / crop.h) : 1;
    const tmp = document.createElement('canvas');
    tmp.width = Math.max(1, Math.round(crop.w * tmpFactor));
    tmp.height = Math.max(1, Math.round(crop.h * tmpFactor));
    try {
      const tctx = tmp.getContext('2d');
      if (!tctx) throw Error(azuT('img.failed_to_create_intermediate_canvas', '無法建立中繼畫布，請縮小尺寸。'));
      tctx.imageSmoothingEnabled = true;
      tctx.imageSmoothingQuality = 'high';
      if (!opts.transparent) {
        tctx.fillStyle = opts.background;
        tctx.fillRect(0, 0, tmp.width, tmp.height);
      }
      if (r.w > 0 && r.h > 0) {
        const tfx = tmp.width / crop.w;
        const tfy = tmp.height / crop.h;
        tctx.drawImage(State.source, r.x, r.y, r.w, r.h, r.dx * tfx, r.dy * tfy, r.w * tfx, r.h * tfy);
      }
      const tfx = tmp.width / crop.w;
      const tfy = tmp.height / crop.h;
      ctx.drawImage(
        tmp,
        g.sx * tfx, g.sy * tfy, g.cw * tfx, g.ch * tfy,
        g.dx * fx, g.dy * fy, g.rw * fx, g.rh * fy
      );
    } finally {
      tmp.width = 1;
      tmp.height = 1;
    }
    return r;
  }
};

/* ============================================================================
 * 5. CROP INTERACTION (8-HANDLE RESIZE, DRAG MOVE, KEYBOARD, WHEEL ZOOM)
 * ========================================================================== */
const CropInteraction = {
  cursorPoint(event) {
    const rect = $('source-view').getBoundingClientRect();
    return {
      x: ((event.clientX - rect.left) * State.source.width) / rect.width,
      y: ((event.clientY - rect.top) * State.source.height) / rect.height
    };
  },

  showHud(x, y, w, h) {
    const hud = $('crop-hud');
    hud.textContent = `${w} × ${h} px  (${x}, ${y})`;
    hud.hidden = false;
  },

  hideHud() {
    $('crop-hud').hidden = true;
  },

  applyBoxEdges(left, top, w, h) {
    const sw = State.source.width;
    const sh = State.source.height;
    w = Math.max(1, Math.min(CONFIG.MAX_SIDE, Math.round(w)));
    h = Math.max(1, Math.min(CONFIG.MAX_SIDE, Math.round(h)));
    if (w * h > CONFIG.MAX_PIXELS) {
      const scale = Math.sqrt(CONFIG.MAX_PIXELS / (w * h));
      w = Math.max(1, Math.floor(w * scale));
      h = Math.max(1, Math.floor(h * scale));
    }
    left = Math.round(left);
    top = Math.round(top);
    if ($('boundary').value === 'clamp') {
      w = Math.min(w, sw);
      h = Math.min(h, sh);
      left = Math.max(0, Math.min(sw - w, left));
      top = Math.max(0, Math.min(sh - h, top));
    }
    $('cw').value = w;
    $('ch').value = h;
    $('cx').value = left + w / 2;
    $('cy').value = top + h / 2;
    if (!$('lock-ratio').checked) State.ratio = w / h;
    try { App.syncResizeToCrop(Pipeline.computeCropSpec()); } catch {}
    this.showHud(left, top, w, h);
    App.schedule();
  },

  handleResizeDrag(drag, point, shiftKey) {
    const handle = drag.handle;
    const clampMode = $('boundary').value === 'clamp';
    const sw = State.source.width;
    const sh = State.source.height;
    const px = clampMode ? Math.max(0, Math.min(sw, point.x)) : point.x;
    const py = clampMode ? Math.max(0, Math.min(sh, point.y)) : point.y;
    const lock = $('lock-ratio').checked || shiftKey;
    const targetRatio = $('lock-ratio').checked ? State.ratio : drag.ratio;

    let left = drag.left;
    let right = drag.right;
    let top = drag.top;
    let bottom = drag.bottom;

    // Single-axis edge handles
    if (handle === 'e' || handle === 'w' || handle === 'n' || handle === 's') {
      if (handle === 'e') right = Math.max(left + 1, Math.round(px));
      if (handle === 'w') left = Math.min(right - 1, Math.round(px));
      if (handle === 's') bottom = Math.max(top + 1, Math.round(py));
      if (handle === 'n') top = Math.min(bottom - 1, Math.round(py));
      let w = right - left;
      let h = bottom - top;
      if (lock && targetRatio > 0) {
        if (handle === 'e' || handle === 'w') {
          h = Math.max(1, Math.round(w / targetRatio));
          top = Math.round((drag.top + drag.bottom) / 2 - h / 2);
        } else {
          w = Math.max(1, Math.round(h * targetRatio));
          left = Math.round((drag.left + drag.right) / 2 - w / 2);
        }
      }
      this.applyBoxEdges(left, top, w, h);
      return;
    }

    // Corner handles (opposite corner stays anchored)
    const anchorX = handle.includes('w') ? drag.right : drag.left;
    const anchorY = handle.includes('n') ? drag.bottom : drag.top;
    let w = Math.max(1, Math.round(handle.includes('w') ? anchorX - px : px - anchorX));
    let h = Math.max(1, Math.round(handle.includes('n') ? anchorY - py : py - anchorY));

    if (lock && targetRatio > 0) {
      if (w / targetRatio >= h) {
        h = Math.max(1, Math.round(w / targetRatio));
      } else {
        w = Math.max(1, Math.round(h * targetRatio));
      }
    }

    const newLeft = handle.includes('w') ? anchorX - w : anchorX;
    const newTop = handle.includes('n') ? anchorY - h : anchorY;
    this.applyBoxEdges(newLeft, newTop, w, h);
  },

  init() {
    const surface = $('surface');

    surface.addEventListener('pointerdown', event => {
      if (!State.source || State.loading || State.exporting || !$('crop-enabled').checked || !event.isPrimary || (event.button !== 0 && event.pointerType !== 'touch')) return;
      try {
        const point = this.cursorPoint(event);
        const spec = Pipeline.computeCropSpec();
        const handleEl = event.target.closest('[data-handle]');
        const handle = handleEl ? handleEl.dataset.handle : null;

        if (handle) {
          State.drag = {
            mode: 'resize',
            handle,
            id: event.pointerId,
            left: spec.x,
            top: spec.y,
            right: spec.x + spec.w,
            bottom: spec.y + spec.h,
            ratio: spec.w / spec.h,
            startX: event.clientX,
            startY: event.clientY,
            moved: false
          };
          this.showHud(spec.x, spec.y, spec.w, spec.h);
        } else {
          const inside = point.x >= spec.x && point.x < spec.x + spec.w && point.y >= spec.y && point.y < spec.y + spec.h;
          if (!inside) App.setCenter(point.x, point.y);
          const cur = Pipeline.computeCropSpec();
          State.drag = {
            mode: 'move',
            id: event.pointerId,
            dx: cur.cx - point.x,
            dy: cur.cy - point.y,
            startX: event.clientX,
            startY: event.clientY,
            inside,
            moved: false
          };
          $('crop-box').classList.add('moving');
        }
        surface.setPointerCapture(event.pointerId);
        surface.focus({ preventScroll: true });
        event.preventDefault();
      } catch (error) {
        setStatus(error.message, true);
      }
    });

    surface.addEventListener('pointermove', event => {
      if (!State.source || State.loading || State.exporting) return;
      const point = this.cursorPoint(event);
      $('cursor').textContent = `(${Math.round(point.x)}, ${Math.round(point.y)})`;
      if (State.drag?.id !== event.pointerId) return;

      const drag = State.drag;
      if (Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY) > 2) drag.moved = true;
      if (!drag.moved) return;

      if (drag.mode === 'resize') {
        this.handleResizeDrag(drag, point, event.shiftKey);
      } else {
        App.setCenter(point.x + drag.dx, point.y + drag.dy);
        try {
          const cur = Pipeline.computeCropSpec();
          this.showHud(cur.x, cur.y, cur.w, cur.h);
        } catch {}
      }
    });

    const endDrag = event => {
      if (State.drag?.id !== event.pointerId) return;
      const drag = State.drag;
      if (drag.mode === 'move' && event.type === 'pointerup' && drag.inside && !drag.moved) {
        const point = this.cursorPoint(event);
        App.setCenter(point.x, point.y);
      }
      State.drag = null;
      $('crop-box').classList.remove('moving');
      this.hideHud();
      if (surface.hasPointerCapture(event.pointerId)) {
        surface.releasePointerCapture(event.pointerId);
      }
      App.normalizeCenter();
      App.schedule();
    };

    for (const ev of ['pointerup', 'pointercancel', 'lostpointercapture']) {
      surface.addEventListener(ev, endDrag);
    }
    surface.addEventListener('pointerleave', () => {
      if (!State.drag) $('cursor').textContent = '—';
    });
    surface.addEventListener('keydown', event => {
      const movement = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
      if (!movement || !State.source || State.loading || State.exporting || !$('crop-enabled').checked || event.ctrlKey || event.metaKey || event.altKey) return;
      try {
        const spec = Pipeline.computeCropSpec();
        const step = event.shiftKey ? 10 : 1;
        event.preventDefault();
        App.setCenter(spec.cx + movement[0] * step, spec.cy + movement[1] * step);
      } catch (error) {
        setStatus(error.message, true);
      }
    });

    // Ctrl/Meta + Wheel zoom in viewer
    $('viewer').addEventListener('wheel', event => {
      if (!State.source || !(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      const factor = event.deltaY < 0 ? 1.15 : 1 / 1.15;
      App.setZoom(State.zoom * factor);
    }, { passive: false });
  }
};

/* ============================================================================
 * 6. FILE & PRESET I/O MODULE
 * ========================================================================== */
const PresetIO = {
  async decodeImage(file) {
    const isSvg = file.type === 'image/svg+xml' || /\.svg$/i.test(file.name);
    if (isSvg) {
      const svgText = await file.text();
      const packer = window.AzuFaviconPacker;
      const dims = packer ? packer.parseSvgDimensions(svgText, 1024, 4096) : { width: 1024, height: 1024 };
      const blob = new Blob([svgText], { type: 'image/svg+xml;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      try {
        const img = new Image();
        img.decoding = 'async';
        img.src = url;
        await img.decode();
        return { img, isSvg: true, svgText, width: dims.width, height: dims.height };
      } finally {
        URL.revokeObjectURL(url);
      }
    }
    if ('createImageBitmap' in window) {
      return await createImageBitmap(file, { imageOrientation: 'from-image' });
    }
    const url = URL.createObjectURL(file);
    try {
      const img = new Image();
      img.src = url;
      await img.decode();
      return img;
    } finally {
      URL.revokeObjectURL(url);
    }
  },

  async loadFile(file) {
    if (!file || State.exporting) return;
    const token = ++State.revision;
    State.loading = true;
    State.drag = null;
    App.update();
    setStatus(azuT('img.reading_image', '正在讀取圖片…'));
    let decoded;
    try {
      if (!/\.(png|jpe?g|webp|svg|gif|bmp|avif)$/i.test(file.name)) {
        throw Error(azuT('img.please_select_a_png_jpg_webp_svg_gif', '請選擇 PNG、JPG、WebP、SVG、GIF、BMP 或 AVIF 圖片。'));
      }
      if (file.size > CONFIG.MAX_BYTES) {
        throw Error(azuT('img.source_file_exceeds_50_mib_please_re', '原檔超過 50 MiB，請先減少檔案大小。'));
      }
      decoded = await this.decodeImage(file);
      if (token !== State.revision) return;
      const isSvg = Boolean(decoded && decoded.isSvg);
      const drawTarget = isSvg ? decoded.img : decoded;
      const w = isSvg ? decoded.width : (decoded.naturalWidth || decoded.width);
      const h = isSvg ? decoded.height : (decoded.naturalHeight || decoded.height);
      if (!w || !h || w > CONFIG.MAX_SIDE || h > CONFIG.MAX_SIDE || w * h > CONFIG.MAX_PIXELS) {
        throw Error(azuT('img.source_image_too_large_max_16_384_px', '原圖太大：單邊最多 16,384 px，總像素最多 3,200 萬。'));
      }
      const candidate = document.createElement('canvas');
      candidate.width = w;
      candidate.height = h;
      const candidateCtx = candidate.getContext('2d');
      if (!candidateCtx) throw Error(azuT('img.unable_to_read_image_try_a_smaller_f', '無法讀取圖片，請嘗試較小檔案。'));
      candidateCtx.imageSmoothingEnabled = true;
      candidateCtx.imageSmoothingQuality = 'high';
      candidateCtx.drawImage(drawTarget, 0, 0, w, h);

      const old = $('source-view');
      candidate.id = 'source-view';
      old.replaceWith(candidate);
      old.width = 1;
      old.height = 1;

      State.source = candidate;
      State.name = file.name;
      State.isSvg = isSvg;
      State.svgText = isSvg ? decoded.svgText : '';
      FaviconModule.syncSvgOption(true);

      if (!$('keep-settings').checked) {
        const prevCw = Number($('cw').value);
        const prevCh = Number($('ch').value);
        $('cw').value = Math.min(w, Number.isInteger(prevCw) && prevCw > 0 ? prevCw : w);
        $('ch').value = Math.min(h, Number.isInteger(prevCh) && prevCh > 0 ? prevCh : h);
        $('cx').value = w / 2;
        $('cy').value = h / 2;
        State.ratio = Number($('cw').value) / Number($('ch').value);
        $('resize-enabled').checked = false;
        $('rw').value = $('crop-enabled').checked ? $('cw').value : w;
        $('rh').value = $('crop-enabled').checked ? $('ch').value : h;
        $('percent').value = '100';
      }

      State.loading = false;
      State.fit = true;
      $('surface').hidden = false;
      $('empty').hidden = true;
      $('image-size').textContent = `${w} × ${h} px`;
      $('file-name').textContent = `${file.name} · ${(file.size / 1024 / 1024).toFixed(2)} MiB`;
      $('cursor').textContent = '—';
      $('viewer').scrollTop = 0;
      $('viewer').scrollLeft = 0;
      App.normalizeCenter();
      App.update();
    } catch (error) {
      if (token === State.revision) {
        State.loading = false;
        App.update();
        setStatus(error.message || azuT('img.unable_to_decode_image', '無法解碼圖片。'), true);
      }
    } finally {
      decoded?.close?.();
      if (token === State.revision) {
        $('upload').value = '';
        $('upload-stage').value = '';
        State.loading = false;
      }
    }
  },

  encodeCanvas(canvas, mime, quality) {
    return new Promise((resolve, reject) => {
      canvas.toBlob(
        blob => (blob ? resolve(blob) : reject(Error(azuT('img.failed_to_generate_image_file_reduce', '無法產生圖檔，請降低尺寸再試。')))),
        mime,
        quality
      );
    });
  },

  defaultFilename(crop, resize) {
    const stem = State.name.replace(/\.[^.]+$/, '') || 'image';
    if (crop.enabled && resize.enabled) return `${stem}_crop_${crop.x}_${crop.y}_${resize.w}x${resize.h}`;
    if (crop.enabled) return `${stem}_crop_${crop.x}_${crop.y}_${crop.w}x${crop.h}`;
    if (resize.enabled) return `${stem}_resized_${resize.w}x${resize.h}`;
    return `${stem}_export`;
  },

  async exportImage() {
    if (!State.source || State.loading || State.exporting) return;
    let crop, resize, opts;
    try {
      crop = Pipeline.computeCropSpec();
      resize = Pipeline.computeResizeSpec(crop);
      opts = Pipeline.outputOptions();
      if (crop.outside && $('boundary').value === 'strict') {
        throw Error(azuT('img.crop_exceeds_image_adjust_settings_f', '裁切區超出原圖，請先調整設定。'));
      }
    } catch (error) {
      setStatus(error.message, true);
      return;
    }
    App.normalizeCenter();
    const base = $('filename').value.trim() || this.defaultFilename(crop, resize);
    const name = base.replace(/[<>:"/\\|?*\x00-\x1f]/g, '_').replace(/[. ]+$/, '').slice(0, 180) || 'image_output';
    State.exporting = true;
    App.update();
    let canvas;
    try {
      await new Promise(requestAnimationFrame);
      canvas = document.createElement('canvas');
      Pipeline.paint(canvas, crop, resize, opts, false);
      const mime = `image/${opts.format}`;
      const blob = await this.encodeCanvas(canvas, mime, opts.quality);
      const extension = { 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp' }[blob.type];
      if (!extension) throw Error(azuT('img.browser_returned_an_unsupported_imag', '瀏覽器回傳了不支援的圖檔格式。'));
      const outName = `${name}.${extension}`;
      downloadBlob(blob, outName, 60000);
      State.exporting = false;
      App.update();
      setStatus(
        azuT('img.started_downloading_px_mib', { p1: outName, p2: resize.w, p3: resize.h, p4: (blob.size / 1024 / 1024).toFixed(2), p5: 
          blob.type !== mime ? azuT('img.selected_format_unsupported_switched', { p1: extension.toUpperCase() }, '所選格式不受支援，已改用 {p1}。') : ''
         }, '已開始下載 {p1}（{p2} × {p3} px，{p4} MiB）。{p5}')
      );
    } catch (error) {
      State.exporting = false;
      App.update();
      setStatus(error.message, true);
    } finally {
      if (canvas) { canvas.width = 1; canvas.height = 1; }
      State.exporting = false;
    }
  },

  exportPresetJson() {
    const data = {
      version: 1,
      crop: {
        enabled: $('crop-enabled').checked,
        w: Number($('cw').value),
        h: Number($('ch').value),
        cx: Number($('cx').value),
        cy: Number($('cy').value),
        lockRatio: $('lock-ratio').checked,
        boundary: $('boundary').value
      },
      resize: {
        enabled: $('resize-enabled').checked,
        mode: $('resize-mode').value,
        w: Number($('rw').value),
        h: Number($('rh').value),
        sampling: $('sampling').value
      },
      output: {
        format: $('format').value,
        quality: Number($('quality').value),
        transparent: $('transparent').checked,
        background: $('background').value
      }
    };
    downloadBlob(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }), 'image_tool_preset.json');
    setStatus(azuT('img.exported_preset_file_image_tool_pres', '已匯出設定檔 image_tool_preset.json。'));
  },

  async importPresetJson(file) {
    if (!file) return;
    try {
      const text = await file.text();
      const data = JSON.parse(text);
      if (data.crop) {
        if (typeof data.crop.enabled === 'boolean') $('crop-enabled').checked = data.crop.enabled;
        if (Number.isFinite(data.crop.w)) $('cw').value = data.crop.w;
        if (Number.isFinite(data.crop.h)) $('ch').value = data.crop.h;
        if (Number.isFinite(data.crop.cx)) $('cx').value = data.crop.cx;
        if (Number.isFinite(data.crop.cy)) $('cy').value = data.crop.cy;
        if (typeof data.crop.lockRatio === 'boolean') $('lock-ratio').checked = data.crop.lockRatio;
        if (['pad', 'clamp', 'strict'].includes(data.crop.boundary)) $('boundary').value = data.crop.boundary;
        if (data.crop.w > 0 && data.crop.h > 0) State.ratio = data.crop.w / data.crop.h;
      }
      if (data.resize) {
        if (typeof data.resize.enabled === 'boolean') $('resize-enabled').checked = data.resize.enabled;
        if (['proportional', 'contain', 'cover', 'stretch'].includes(data.resize.mode)) $('resize-mode').value = data.resize.mode;
        if (Number.isFinite(data.resize.w)) $('rw').value = data.resize.w;
        if (Number.isFinite(data.resize.h)) $('rh').value = data.resize.h;
        if (['smooth', 'pixel'].includes(data.resize.sampling)) $('sampling').value = data.resize.sampling;
      }
      if (data.output) {
        if (['png', 'jpeg', 'webp'].includes(data.output.format)) $('format').value = data.output.format;
        if (Number.isFinite(data.output.quality)) $('quality').value = Math.max(1, Math.min(100, data.output.quality));
        if (typeof data.output.transparent === 'boolean') $('transparent').checked = data.output.transparent;
        if (typeof data.output.background === 'string') $('background').value = data.output.background;
      }
      App.update();
      setStatus(azuT('img.imported_config', { p1: file.name }, '已匯入設定檔 {p1}。'));
    } catch {
      setStatus(azuT('img.invalid_preset_file_select_a_json_ex', '設定檔格式無效，請確認為本工具匯出的 JSON 檔。'), true);
    } finally {
      $('import-preset').value = '';
    }
  }
};

/* ============================================================================
 * 6.5 FAVICON / APP ICON PACKAGER MODULE
 * ========================================================================== */
const FaviconModule = {
  PREVIEW_SPECS: [
    { id: 'fav-prev-16', size: 16, apple: false },
    { id: 'fav-prev-32', size: 32, apple: false },
    { id: 'fav-prev-48', size: 48, apple: false },
    { id: 'fav-prev-180', size: 48, apple: true },
    { id: 'fav-prev-192', size: 48, apple: false }
  ],

  getOptions() {
    const paddingPct = Math.max(0, Math.min(24, Number($('fav-padding')?.value || 0)));
    const bg = $('fav-bg')?.value || '#0f172a';
    const themeColor = $('fav-theme-color')?.value || '#0f172a';
    return {
      fit: $('fav-fit')?.value === 'cover' ? 'cover' : 'contain',
      paddingPct,
      bg,
      themeColor,
      appleOpaque: Boolean($('fav-apple-opaque')?.checked),
      transparentIcons: Boolean($('fav-transparent')?.checked),
      includeIco: Boolean($('fav-inc-ico')?.checked),
      includeSvg: Boolean(State.isSvg && $('fav-inc-svg')?.checked),
      includePng32: Boolean($('fav-inc-png32')?.checked),
      includeApple: Boolean($('fav-inc-apple')?.checked),
      includePwa: Boolean($('fav-inc-pwa')?.checked),
      includeManifest: Boolean($('fav-inc-manifest')?.checked),
      basePath: $('fav-base-path')?.value ?? '/',
      appName: $('fav-app-name')?.value ?? 'My Site',
      shortName: $('fav-short-name')?.value ?? ''
    };
  },

  syncSvgOption(resetChecked = false) {
    const cb = $('fav-inc-svg');
    const note = $('fav-source-note');
    if (cb) {
      cb.disabled = !State.isSvg;
      if (resetChecked || !State.isSvg) cb.checked = State.isSvg;
    }
    if (note) {
      note.textContent = State.isSvg
        ? azuT('img.svg_loaded_status', '已載入向量 SVG：打包時會直接附帶原始 favicon.svg，並以高解析度輸出各尺寸 PNG 與 ICO。')
        : State.source
          ? azuT('img.raster_image_loaded_progressive_down', '已載入點陣圖片：將依目前裁切範圍自動多階降採樣，產出清晰的多尺寸 ICO、iOS 與 PWA 圖示。')
          : azuT('img.load_a_png_or_svg_to_generate_multi', '載入 PNG 或 SVG 後，直接依目前裁切範圍產出多尺寸 ICO、Apple Touch Icon、PWA 圖示與 HTML 片段。');
    }
  },

  buildMetaFiles(opts) {
    const packer = window.AzuFaviconPacker;
    if (!packer) return { snippet: '', manifest: '' };
    return {
      snippet: packer.buildFaviconHeadSnippet({
        basePath: opts.basePath,
        includeIco: opts.includeIco,
        includeSvg: opts.includeSvg,
        includePng32: opts.includePng32,
        includeApple: opts.includeApple,
        includeManifest: opts.includeManifest,
        themeColor: opts.themeColor
      }),
      manifest: packer.buildWebManifest({
        appName: opts.appName,
        shortName: opts.shortName,
        themeColor: opts.themeColor,
        bgColor: opts.bg,
        basePath: opts.basePath,
        includePwa: opts.includePwa
      })
    };
  },

  updateMetaOutputs(opts = this.getOptions()) {
    if ($('fav-padding-val')) $('fav-padding-val').textContent = `${opts.paddingPct}%`;
    if ($('fav-bg-hex')) $('fav-bg-hex').textContent = opts.bg;
    if ($('fav-theme-hex')) $('fav-theme-hex').textContent = opts.themeColor;
    const { snippet, manifest } = this.buildMetaFiles(opts);
    if ($('fav-head-snippet')) $('fav-head-snippet').value = snippet;
    if ($('fav-manifest-preview')) $('fav-manifest-preview').value = manifest;
  },

  syncButtons(crop, opts = this.getOptions()) {
    const busy = !State.source || State.loading || State.exporting || !crop;
    const anyAsset = opts.includeIco || opts.includeSvg || opts.includePng32 || opts.includeApple || opts.includePwa || opts.includeManifest;
    if ($('btn-fav-zip')) $('btn-fav-zip').disabled = busy || !anyAsset;
    if ($('btn-fav-ico')) $('btn-fav-ico').disabled = busy;
    if ($('fav-apply-square')) $('fav-apply-square').disabled = !State.source || State.loading || State.exporting;
    return busy;
  },

  buildCropCanvas(crop) {
    const { canvas, ctx } = createHiResCanvas(crop.w, crop.h, azuT('img.unable_to_create_intermediate_crop_c', '無法建立裁切中繼畫布。'));
    const r = Pipeline.intersection(crop, State.source.width, State.source.height);
    if (r.w > 0 && r.h > 0) {
      ctx.drawImage(State.source, r.x, r.y, r.w, r.h, r.dx, r.dy, r.w, r.h);
    }
    return canvas;
  },

  renderSquareIcon(cropCanvas, size, opts, isApple) {
    const { canvas: out, ctx } = createHiResCanvas(size, size, azuT('img.unable_to_create_icon_output_canvas', '無法建立圖示輸出畫布。'));
    if (isApple ? opts.appleOpaque : !opts.transparentIcons) {
      ctx.fillStyle = opts.bg;
      ctx.fillRect(0, 0, size, size);
    }

    const pad = Math.round(size * (opts.paddingPct / 100));
    const inner = Math.max(1, size - pad * 2);
    const g = Pipeline.resizeGeometry(cropCanvas.width, cropCanvas.height, inner, inner, opts.fit);

    let { canvas: cur, ctx: cctx } = createHiResCanvas(Math.round(g.cw), Math.round(g.ch));
    cctx.drawImage(cropCanvas, g.sx, g.sy, g.cw, g.ch, 0, 0, cur.width, cur.height);

    const targetW = Math.max(1, Math.round(g.rw));
    const targetH = Math.max(1, Math.round(g.rh));
    while (cur.width > targetW * 2 && cur.height > targetH * 2) {
      const { canvas: next, ctx: nctx } = createHiResCanvas(
        Math.max(targetW, Math.round(cur.width / 2)),
        Math.max(targetH, Math.round(cur.height / 2))
      );
      nctx.drawImage(cur, 0, 0, cur.width, cur.height, 0, 0, next.width, next.height);
      disposeCanvas(cur);
      cur = next;
    }

    ctx.drawImage(cur, 0, 0, cur.width, cur.height, pad + g.dx, pad + g.dy, g.rw, g.rh);
    disposeCanvas(cur);
    return out;
  },

  updatePreviews(crop) {
    this.syncSvgOption(false);
    const opts = this.getOptions();
    this.updateMetaOutputs(opts);
    const busy = this.syncButtons(crop, opts);

    if (busy) {
      for (const s of this.PREVIEW_SPECS) {
        const el = $(s.id);
        const ctx = el?.getContext('2d');
        if (ctx) ctx.clearRect(0, 0, el.width, el.height);
      }
      return;
    }
    if (State.activeTab !== 'favicon') return;

    const cropCanvas = this.buildCropCanvas(crop);
    try {
      for (const s of this.PREVIEW_SPECS) {
        const el = $(s.id);
        if (!el) continue;
        const rendered = this.renderSquareIcon(cropCanvas, s.size, opts, s.apple);
        try {
          el.width = s.size;
          el.height = s.size;
          const ctx = el.getContext('2d');
          ctx.clearRect(0, 0, s.size, s.size);
          ctx.drawImage(rendered, 0, 0);
        } finally {
          disposeCanvas(rendered);
        }
      }
    } finally {
      disposeCanvas(cropCanvas);
    }
  },

  async buildIcoBytes(getPng) {
    const items = [];
    for (const sz of [16, 32, 48]) {
      items.push({ size: sz, png: await getPng(sz, false) });
    }
    return window.AzuFaviconPacker.encodeIcoFromPngs(items);
  },

  async runExport(statusMsg, errFallback, runner) {
    if (!State.source || State.loading || State.exporting || !window.AzuFaviconPacker) return;
    let crop, opts;
    try {
      crop = Pipeline.computeCropSpec();
      opts = this.getOptions();
      if (crop.outside && $('boundary').value === 'strict') {
        throw Error(azuT('img.crop_exceeds_image_adjust_settings_f', '裁切區超出原圖，請先調整設定。'));
      }
    } catch (error) {
      setStatus(error.message, true);
      return;
    }

    State.exporting = true;
    App.update();
    setStatus(statusMsg);

    let cropCanvas = null;
    try {
      await new Promise(requestAnimationFrame);
      cropCanvas = this.buildCropCanvas(crop);
      const pngCache = new Map();
      const getPng = async (sz, isApple = false) => {
        const key = `${sz}:${isApple ? 'a' : 'n'}`;
        if (pngCache.has(key)) return pngCache.get(key);
        const c = this.renderSquareIcon(cropCanvas, sz, opts, isApple);
        try {
          const blob = await PresetIO.encodeCanvas(c, 'image/png', 1);
          const bytes = new Uint8Array(await blob.arrayBuffer());
          pngCache.set(key, bytes);
          return bytes;
        } finally {
          disposeCanvas(c);
        }
      };

      const result = await runner({ packer: window.AzuFaviconPacker, opts, getPng });
      State.exporting = false;
      App.update();
      setStatus(result.status);
      if (result.toast && window.azuToast) window.azuToast(result.toast);
    } catch (error) {
      State.exporting = false;
      App.update();
      setStatus(error.message || errFallback, true);
    } finally {
      disposeCanvas(cropCanvas);
      State.exporting = false;
    }
  },

  exportIcoOnly() {
    return this.runExport(
      azuT('img.generating_multi_size_favicon_ico_16', '正在產生多尺寸 favicon.ico（16 / 32 / 48 px）…'),
      azuT('img.failed_to_generate_favicon_ico', '產生 favicon.ico 失敗。'),
      async ({ getPng }) => {
        const icoBytes = await this.buildIcoBytes(getPng);
        downloadBlob(new Blob([icoBytes], { type: 'image/x-icon' }), 'favicon.ico');
        return {
          status: azuT('img.downloaded_favicon_ico_16_32_48_px_k', { p1: (icoBytes.length / 1024).toFixed(1) }, '已下載 favicon.ico（16/32/48 px，{p1} KB）。'),
          toast: azuT('img.downloaded_multi_size_favicon_ico', '已下載多尺寸 favicon.ico')
        };
      }
    );
  },

  exportZipBundle() {
    return this.runExport(
      azuT('img.packaging_favicon_app_icon_zip', '正在打包 Favicon / App Icon ZIP…'),
      azuT('img.failed_to_package_favicon_zip', '打包 Favicon ZIP 失敗。'),
      async ({ packer, opts, getPng }) => {
        const entries = [];
        if (opts.includeIco) {
          entries.push({ name: 'favicon.ico', data: await this.buildIcoBytes(getPng) });
        }
        if (opts.includeSvg && State.isSvg && State.svgText) {
          entries.push({ name: 'favicon.svg', data: State.svgText });
        }
        if (opts.includePng32) {
          entries.push({ name: 'favicon-32x32.png', data: await getPng(32, false) });
        }
        if (opts.includeApple) {
          entries.push({ name: 'apple-touch-icon.png', data: await getPng(180, true) });
        }
        if (opts.includePwa) {
          entries.push({ name: 'icon-192.png', data: await getPng(192, false) });
          entries.push({ name: 'icon-512.png', data: await getPng(512, false) });
        }
        if (opts.includeManifest) {
          const { snippet, manifest } = this.buildMetaFiles(opts);
          entries.push({ name: 'site.webmanifest', data: manifest });
          entries.push({ name: 'head-snippet.html', data: snippet });
        }
        if (!entries.length) {
          throw Error(azuT('img.please_select_at_least_one_bundle_ou', '請至少勾選一項打包輸出項目。'));
        }
        const zipBytes = packer.buildStoreZip(entries);
        downloadBlob(new Blob([zipBytes], { type: 'application/zip' }), 'favicon-bundle.zip');
        return {
          status: azuT('img.downloaded_favicon_bundle_zip_file_s', { p1: entries.length, p2: (zipBytes.length / 1024).toFixed(1) }, '已下載 favicon-bundle.zip（共 {p1} 個檔案，{p2} KB）。'),
          toast: azuT('img.packaged_and_downloaded_favicon_file', { p1: entries.length }, '已打包下載 {p1} 個 Favicon 檔案')
        };
      }
    );
  },

  applySquareCrop() {
    if (!State.source) return;
    const side = Math.min(State.source.width, State.source.height);
    $('crop-enabled').checked = true;
    $('cw').value = side;
    $('ch').value = side;
    $('lock-ratio').checked = true;
    State.ratio = 1;
    App.align(0.5, 0.5);
    setStatus(azuT('img.applied_centered_1_1_crop_px', { p1: side, p2: side }, '已套用 1:1 置中裁切（{p1} × {p2} px）。'));
  },

  async copyText(textareaId, label) {
    const el = $(textareaId);
    if (!el || !el.value) return;
    let ok = false;
    if (typeof window.azuCopyText === 'function') {
      ok = Boolean(await window.azuCopyText(el.value));
    } else {
      try {
        await navigator.clipboard.writeText(el.value);
        ok = true;
      } catch {
        el.select();
        ok = document.execCommand('copy');
      }
    }
    if (ok) {
      setStatus(azuT('img.copied_to_clipboard', { p1: label }, '已複製 {p1} 至剪貼簿。'));
      if (window.azuToast) window.azuToast(azuT('img.copied', { p1: label }, '已複製 {p1}'));
    }
  },

  bindEvents() {
    for (const id of ['fav-fit', 'fav-padding', 'fav-bg', 'fav-apple-opaque', 'fav-transparent']) {
      const el = $(id);
      if (el) el.addEventListener('input', () => App.schedule());
    }
    for (const id of [
      'fav-theme-color', 'fav-inc-ico', 'fav-inc-svg', 'fav-inc-png32',
      'fav-inc-apple', 'fav-inc-pwa', 'fav-inc-manifest',
      'fav-base-path', 'fav-app-name', 'fav-short-name'
    ]) {
      const el = $(id);
      if (el) {
        el.addEventListener('input', () => {
          const opts = this.getOptions();
          this.updateMetaOutputs(opts);
          this.syncButtons(State.lastValidCrop, opts);
        });
      }
    }
    if ($('fav-apply-square')) $('fav-apply-square').addEventListener('click', () => this.applySquareCrop());
    if ($('btn-fav-zip')) $('btn-fav-zip').addEventListener('click', () => this.exportZipBundle());
    if ($('btn-fav-ico')) $('btn-fav-ico').addEventListener('click', () => this.exportIcoOnly());
    if ($('btn-copy-head')) $('btn-copy-head').addEventListener('click', () => this.copyText('fav-head-snippet', azuT('img.head_html_snippet', '<head> HTML 片段')));
    if ($('btn-copy-manifest')) $('btn-copy-manifest').addEventListener('click', () => this.copyText('fav-manifest-preview', 'site.webmanifest'));
  }
};

/* ============================================================================
 * 7. APP CONTROLLER
 * ========================================================================== */
const App = {
  updateView() {
    if (!State.source) return;
    if (State.fit) {
      State.zoom = Math.min(
        1,
        Math.max(1, $('viewer').clientWidth - 44) / State.source.width,
        Math.max(1, $('viewer').clientHeight - 44) / State.source.height
      );
    }
    const w = State.source.width * State.zoom;
    const h = State.source.height * State.zoom;
    $('surface').style.width = `${w}px`;
    $('surface').style.height = `${h}px`;
    $('source-view').style.width = `${w}px`;
    $('source-view').style.height = `${h}px`;
    $('zoom').value = Number((State.zoom * 100).toFixed(1));
    $('view-scale').textContent = `${(State.zoom * 100).toFixed(1)}%${State.fit ? azuT('img.fit_suffix', '（適合）') : ''}`;
  },

  setZoom(nextZoom) {
    if (!State.source) return;
    State.fit = false;
    State.zoom = Math.max(0.01, Math.min(4, nextZoom));
    this.update();
  },

  updateOverlay(crop) {
    if (!crop.enabled) {
      $('crop-box').hidden = true;
      $('crop-mask').hidden = true;
      $('surface').classList.add('no-crop');
      return;
    }
    $('surface').classList.remove('no-crop');
    const rect = $('source-view').getBoundingClientRect();
    const sx = rect.width / State.source.width;
    const sy = rect.height / State.source.height;
    const style = {
      left: `${crop.x * sx}px`,
      top: `${crop.y * sy}px`,
      width: `${crop.w * sx}px`,
      height: `${crop.h * sy}px`
    };
    Object.assign($('crop-box').style, style);
    Object.assign($('crop-mask').style, style);
    $('crop-box').hidden = false;
    $('crop-mask').hidden = false;
  },

  syncResizeToCrop(crop) {
    if (!$('resize-enabled').checked) {
      $('rw').value = crop.w;
      $('rh').value = crop.h;
      $('percent').value = '100';
    } else if ($('resize-mode').value === 'proportional') {
      const rw = Number($('rw').value);
      if (Number.isInteger(rw) && rw > 0 && crop.w > 0) {
        $('rh').value = Math.max(1, Math.round((rw * crop.h) / crop.w));
        $('percent').value = Number(((rw / crop.w) * 100).toFixed(2));
      }
    }
  },

  update() {
    PanelRouter.syncDots();
    const cropOn = $('crop-enabled').checked;
    const resizeOn = $('resize-enabled').checked;
    $('crop-controls').classList.toggle('dimmed', !cropOn);
    $('crop-off-note').hidden = cropOn;
    $('resize-controls').classList.toggle('dimmed', !resizeOn);
    $('resize-off-note').hidden = resizeOn;
    $('mode-hint').textContent = CONFIG.RESIZE_HINTS[$('resize-mode').value];

    const png = $('format').value === 'png';
    const jpg = $('format').value === 'jpeg';
    $('quality').disabled = png;
    $('quality-value').textContent = png ? azuT('img.lossless', '無損') : `${$('quality').value}%`;
    $('transparent').disabled = jpg;
    $('background').disabled = !jpg && $('transparent').checked;
    $('format-hint').textContent = jpg
      ? azuT('img.jpg_no_alpha_note', 'JPG 不支援透明，透明區會填入背景色。')
      : png
        ? azuT('img.png_lossless_note', 'PNG 為無損格式；品質滑桿不影響 PNG。')
        : azuT('img.webp_supports_transparency_the_quali', 'WebP 支援透明；品質滑桿影響壓縮率。');

    const busy = !State.source || State.loading || State.exporting;
    $('btn-export').disabled = true;
    $('btn-export-top').disabled = true;
    for (const el of document.querySelectorAll('[data-ratio],[data-align],[data-percent],[data-size],#ratio-source,#whole-image,#swap-size,#fit,#actual-size,#zoom-in,#zoom-out,#apply-scale,#reset-resize,#match-crop-ratio,#quick-reset-all')) {
      el.disabled = busy;
    }
    if (!State.source) {
      State.lastValidCrop = null;
      FaviconModule.updatePreviews(null);
      return;
    }

    this.updateView();
    try {
      const crop = Pipeline.computeCropSpec();
      if (crop.enabled && $('boundary').value === 'clamp' && !State.drag) {
        $('cx').value = crop.cx;
        $('cy').value = crop.cy;
      }
      this.updateOverlay(crop);
      const resize = Pipeline.computeResizeSpec(crop);
      const r = Pipeline.paint($('result'), crop, resize, Pipeline.outputOptions(), true);
      $('result').hidden = false;
      $('result-empty').hidden = true;

      $('fact-original').textContent = `${State.source.width} × ${State.source.height} px`;
      $('fact-crop').textContent = crop.enabled ? `${crop.w} × ${crop.h} px` : azuT('img.uncropped_original', '未裁切（原圖）');
      $('fact-output').textContent = `${resize.w} × ${resize.h} px（${resize.scaleText}）`;

      const cropLine = crop.enabled
        ? azuT('img.top_left_center_ncrop_px', { p1: crop.x, p2: crop.y, p3: crop.cx, p4: crop.cy, p5: crop.w, p6: crop.h }, '左上：({p1}, {p2})  中心：({p3}, {p4})\n裁切：{p5} × {p6} px')
        : azuT('img.crop_disabled_px', { p1: crop.w, p2: crop.h }, '裁切：未啟用（{p1} × {p2} px）');
      const resizeLine = resize.enabled
        ? azuT('img.output_px', { p1: resize.w, p2: resize.h, p3: resize.scaleText }, '輸出：{p1} × {p2} px（{p3}）')
        : azuT('img.output_px_1_1_native', { p1: resize.w, p2: resize.h }, '輸出：{p1} × {p2} px（1:1 原像素）');
      $('selection-info').textContent = `${cropLine}\n${resizeLine}`;

      const emptyCrop = r.w === 0 || r.h === 0;
      const isUpscale = resize.enabled && (resize.w > crop.w || resize.h > crop.h);
      let note = '';
      if (crop.outside) {
        note = emptyCrop
          ? azuT('img.crop_region_is_completely_outside_th', '裁切區完全位於原圖外，留白模式將輸出空白圖。')
          : azuT('img.areas_outside_the_original_image_wil', { p1: r.w, p2: r.h }, '超出原圖區域將留白；有效原圖區域為 {p1} × {p2} px。');
      } else if (isUpscale) {
        note = azuT('img.output_size_is_larger_than_crop_sour', '輸出尺寸大於裁切來源（放大處理）。');
      } else {
        note = crop.enabled ? azuT('img.crop_inside_source_note', '裁切區完整位於原圖內。') : azuT('img.passing_full_source_image_to_output', '以完整原圖進入輸出階段。');
      }
      $('boundary-note').textContent = note;
      $('boundary-note').classList.toggle('warning', crop.outside || isUpscale);

      if (crop.outside && $('boundary').value === 'strict') {
        throw Error(azuT('img.crop_exceeds_image_export_stopped_re', '裁切區超出原圖，已停止下載。請調整位置、縮小裁切區或切換邊界模式。'));
      }

      State.lastValidCrop = crop;
      FaviconModule.updatePreviews(crop);
      const canExport = !State.loading && !State.exporting;
      $('btn-export').disabled = !canExport;
      $('btn-export-top').disabled = !canExport;
      setStatus(State.exporting ? azuT('img.generating_image', '正在產生圖檔…') : State.loading ? azuT('img.reading_image', '正在讀取圖片…') : azuT('img.live_preview_updated_ready_to_downlo', '即時預覽已更新，可以下載。'));
    } catch (error) {
      if (!error.message.startsWith(azuT('img.crop_exceeds_image', '裁切區超出原圖'))) {
        $('crop-box').hidden = true;
        $('crop-mask').hidden = true;
        $('result').hidden = true;
        $('result-empty').hidden = false;
        $('result-empty').textContent = azuT('img.please_fix_settings', '請修正設定');
        $('selection-info').textContent = azuT('img.invalid_parameters', '目前參數無效');
        $('boundary-note').textContent = '';
      }
      State.lastValidCrop = null;
      FaviconModule.updatePreviews(null);
      setStatus(error.message, true);
    }
  },

  schedule() {
    cancelAnimationFrame(State.frame);
    State.frame = requestAnimationFrame(() => this.update());
  },

  normalizeCenter() {
    if (!$('crop-enabled').checked) return;
    try {
      const spec = Pipeline.computeCropSpec();
      $('cx').value = spec.cx;
      $('cy').value = spec.cy;
    } catch {}
  },

  setCenter(cx, cy) {
    if (!State.source || State.loading || State.exporting || !$('crop-enabled').checked) return;
    $('cx').value = Math.round(cx * 2) / 2;
    $('cy').value = Math.round(cy * 2) / 2;
    this.normalizeCenter();
    this.schedule();
  },

  align(horizontal, vertical) {
    if (!State.source || !$('crop-enabled').checked) return;
    try {
      const { w, h } = Pipeline.computeCropSpec();
      this.setCenter(
        Math.round((State.source.width - w) * horizontal) + w / 2,
        Math.round((State.source.height - h) * vertical) + h / 2
      );
    } catch (error) {
      setStatus(error.message, true);
    }
  },

  changeCropSize(axis) {
    if ($('lock-ratio').checked) {
      const n = Number($(axis).value);
      if (Number.isInteger(n) && n > 0) {
        $(axis === 'cw' ? 'ch' : 'cw').value = Math.max(
          1,
          Math.round(axis === 'cw' ? n / State.ratio : n * State.ratio)
        );
      }
    }
    try { this.syncResizeToCrop(Pipeline.computeCropSpec()); } catch {}
    this.schedule();
  },

  setCropRatio(ratio) {
    if (!$('crop-enabled').checked) $('crop-enabled').checked = true;
    try {
      const w = readNumber('cw', azuT('img.crop_width', '裁切寬度'));
      if (!Number.isInteger(w) || w < 1) throw Error(azuT('img.enter_a_valid_integer_crop_width_fir', '請先輸入有效的整數裁切寬度。'));
      State.ratio = ratio;
      $('ch').value = Math.max(1, Math.round(w / ratio));
      $('lock-ratio').checked = true;
      this.normalizeCenter();
      this.syncResizeToCrop(Pipeline.computeCropSpec());
      this.update();
    } catch (error) {
      setStatus(error.message, true);
    }
  },

  changeResizeAxis(axis) {
    if (!State.source) return;
    if ($('resize-mode').value !== 'proportional') {
      this.schedule();
      return;
    }
    try {
      const crop = Pipeline.computeCropSpec();
      const n = Number($(axis).value);
      if (Number.isInteger(n) && n > 0 && crop.w > 0 && crop.h > 0) {
        $(axis === 'rw' ? 'rh' : 'rw').value = Math.max(
          1,
          Math.round(axis === 'rw' ? (n * crop.h) / crop.w : (n * crop.w) / crop.h)
        );
        $('percent').value = Number(((n / (axis === 'rw' ? crop.w : crop.h)) * 100).toFixed(2));
      }
    } catch {}
    this.schedule();
  },

  applyPercentScale(percent) {
    if (!State.source || State.loading || State.exporting) return;
    const n = Number(percent);
    if (!Number.isFinite(n) || n <= 0 || n > 10000) {
      setStatus(azuT('img.scale_percentage_must_be_greater_tha', '縮放倍率須大於 0，且不超過 10,000%。'), true);
      return;
    }
    try {
      const crop = Pipeline.computeCropSpec();
      $('resize-enabled').checked = true;
      $('resize-mode').value = 'proportional';
      $('percent').value = n;
      $('rw').value = Math.max(1, Math.round((crop.w * n) / 100));
      $('rh').value = Math.max(1, Math.round((crop.h * n) / 100));
      this.update();
    } catch (error) {
      setStatus(error.message, true);
    }
  },

  applyPresetSize(w, h) {
    if (!State.source || State.loading || State.exporting) return;
    try {
      const crop = Pipeline.computeCropSpec();
      $('resize-enabled').checked = true;
      $('rw').value = w;
      $('rh').value = h;
      const sameRatio = Math.abs(w / h - crop.w / crop.h) < 0.005;
      if ($('resize-mode').value === 'proportional' && !sameRatio) {
        $('resize-mode').value = 'cover';
      }
      $('percent').value = Number(((w / crop.w) * 100).toFixed(2));
      this.update();
      if (!sameRatio && $('resize-mode').value === 'cover') {
        setStatus(azuT('img.applied_px_switched_to_cover_crop_mo', { p1: w, p2: h }, '已套用 {p1}×{p2} px（因比例不同，已切換為「填滿＋裁切」模式）。'));
      }
    } catch (error) {
      setStatus(error.message, true);
    }
  },

  resetAll() {
    if (!State.source) return;
    const w = State.source.width;
    const h = State.source.height;
    $('crop-enabled').checked = true;
    $('lock-ratio').checked = false;
    $('cw').value = w;
    $('ch').value = h;
    $('cx').value = w / 2;
    $('cy').value = h / 2;
    State.ratio = w / h;
    $('boundary').value = 'pad';
    $('resize-enabled').checked = false;
    $('resize-mode').value = 'proportional';
    $('rw').value = w;
    $('rh').value = h;
    $('percent').value = '100';
    State.fit = true;
    this.update();
    setStatus(azuT('img.reset_crop_and_resize_parameters_to', '已將裁切與縮放參數重設為原圖尺寸。'));
  },

  bindEvents() {
    // File upload & drag-drop (both left dropzone and center viewer)
    $('upload').addEventListener('change', e => PresetIO.loadFile(e.target.files[0]));
    $('upload-stage').addEventListener('change', e => PresetIO.loadFile(e.target.files[0]));

    for (const ev of ['dragenter', 'dragover']) {
      $('drop').addEventListener(ev, e => { e.preventDefault(); $('drop').classList.add('drag'); });
      $('viewer').addEventListener(ev, e => { e.preventDefault(); $('viewer').classList.add('drag-over'); });
    }
    for (const ev of ['dragleave', 'drop']) {
      $('drop').addEventListener(ev, e => { e.preventDefault(); $('drop').classList.remove('drag'); });
      $('viewer').addEventListener(ev, e => { e.preventDefault(); $('viewer').classList.remove('drag-over'); });
    }
    $('drop').addEventListener('drop', e => PresetIO.loadFile(e.dataTransfer.files[0]));
    $('viewer').addEventListener('drop', e => PresetIO.loadFile(e.dataTransfer.files[0]));
    window.addEventListener('dragover', e => e.preventDefault());
    window.addEventListener('drop', e => e.preventDefault());

    $('quick-reset-all').addEventListener('click', () => this.resetAll());

    // Crop controls
    $('crop-enabled').addEventListener('change', () => {
      if (State.source) {
        try { this.syncResizeToCrop(Pipeline.computeCropSpec()); } catch {}
      }
      this.update();
    });
    for (const id of ['cw', 'ch']) $(id).addEventListener('input', () => this.changeCropSize(id));
    for (const id of ['cx', 'cy']) $(id).addEventListener('input', () => this.schedule());
    for (const id of ['cw', 'ch', 'cx', 'cy']) {
      $(id).addEventListener('change', () => { this.normalizeCenter(); this.update(); });
    }
    $('lock-ratio').addEventListener('change', () => {
      if (!$('lock-ratio').checked) return;
      try {
        const spec = Pipeline.computeCropSpec();
        State.ratio = spec.w / spec.h;
      } catch (error) {
        $('lock-ratio').checked = false;
        setStatus(error.message, true);
      }
    });
    for (const btn of document.querySelectorAll('[data-ratio]')) {
      btn.addEventListener('click', () => this.setCropRatio(Number(btn.dataset.ratio)));
    }
    for (const btn of document.querySelectorAll('[data-align]')) {
      btn.addEventListener('click', () => this.align(...btn.dataset.align.split(',').map(Number)));
    }
    $('ratio-source').addEventListener('click', () => {
      if (State.source) this.setCropRatio(State.source.width / State.source.height);
    });
    $('swap-size').addEventListener('click', () => {
      const wVal = $('cw').value;
      $('cw').value = $('ch').value;
      $('ch').value = wVal;
      const w = Number($('cw').value);
      const h = Number($('ch').value);
      if (w > 0 && h > 0 && Number.isFinite(w / h)) State.ratio = w / h;
      this.normalizeCenter();
      try { this.syncResizeToCrop(Pipeline.computeCropSpec()); } catch {}
      this.update();
    });
    $('whole-image').addEventListener('click', () => {
      if (!State.source) return;
      $('crop-enabled').checked = true;
      $('cw').value = State.source.width;
      $('ch').value = State.source.height;
      State.ratio = State.source.width / State.source.height;
      this.align(0.5, 0.5);
      try { this.syncResizeToCrop(Pipeline.computeCropSpec()); } catch {}
      this.update();
    });

    // Resize controls
    $('resize-enabled').addEventListener('change', () => {
      if (State.source && $('resize-enabled').checked) {
        try {
          const crop = Pipeline.computeCropSpec();
          const rw = Number($('rw').value);
          const rh = Number($('rh').value);
          if (!Number.isInteger(rw) || rw < 1 || !Number.isInteger(rh) || rh < 1) {
            $('rw').value = crop.w;
            $('rh').value = crop.h;
          }
          if ($('resize-mode').value === 'proportional') this.syncResizeToCrop(crop);
        } catch {}
      }
      this.update();
    });
    for (const axis of ['rw', 'rh']) {
      $(axis).addEventListener('input', () => this.changeResizeAxis(axis));
    }
    $('resize-mode').addEventListener('change', () => {
      if ($('resize-mode').value === 'proportional') this.changeResizeAxis('rw');
      else this.update();
    });
    $('apply-scale').addEventListener('click', () => this.applyPercentScale($('percent').value));
    $('percent').addEventListener('keydown', e => {
      if (window.azuIsPlainEnter(e)) this.applyPercentScale(e.target.value);
    });
    for (const btn of document.querySelectorAll('[data-percent]')) {
      btn.addEventListener('click', () => this.applyPercentScale(btn.dataset.percent));
    }
    $('reset-resize').addEventListener('click', () => this.applyPercentScale(100));
    for (const btn of document.querySelectorAll('[data-size]')) {
      btn.addEventListener('click', () => {
        const [w, h] = btn.dataset.size.split('x').map(Number);
        this.applyPresetSize(w, h);
      });
    }
    $('match-crop-ratio').addEventListener('click', () => {
      if (!State.source) return;
      try {
        const w = readNumber('rw', azuT('img.output_width', '輸出寬度'));
        const h = readNumber('rh', azuT('img.output_height', '輸出高度'));
        if (w < 1 || h < 1) throw Error(azuT('img.enter_valid_output_width_and_height', '請先輸入有效的輸出寬高。'));
        this.setCropRatio(w / h);
        if ($('resize-enabled').checked) {
          $('resize-mode').value = 'proportional';
          this.update();
        }
        setStatus(azuT('img.aligned_crop_aspect_ratio_to', { p1: w, p2: h }, '已將裁切區長寬比對齊至 {p1}:{p2}。'));
      } catch (error) {
        setStatus(error.message, true);
      }
    });

    // Export, Preset IO & Zoom controls
    for (const id of ['boundary', 'sampling', 'format', 'background', 'transparent', 'quality']) {
      $(id).addEventListener('input', () => this.schedule());
    }
    $('fit').addEventListener('click', () => { State.fit = true; this.update(); });
    $('actual-size').addEventListener('click', () => this.setZoom(1));
    $('zoom-in').addEventListener('click', () => this.setZoom(State.zoom * 1.25));
    $('zoom-out').addEventListener('click', () => this.setZoom(State.zoom / 1.25));
    $('zoom').addEventListener('change', () => {
      try {
        const percent = readNumber('zoom', azuT('img.zoom_level', '檢視倍率'));
        if (percent < 1 || percent > 400) throw Error(azuT('img.custom_zoom_must_be_between_1_and_40', '自訂檢視倍率須介於 1% 與 400%。'));
        this.setZoom(percent / 100);
      } catch (error) {
        setStatus(error.message, true);
      }
    });
    $('btn-export').addEventListener('click', () => PresetIO.exportImage());
    $('btn-export-top').addEventListener('click', () => PresetIO.exportImage());
    $('btn-export-preset').addEventListener('click', () => PresetIO.exportPresetJson());
    $('import-preset').addEventListener('change', e => PresetIO.importPresetJson(e.target.files[0]));
    FaviconModule.bindEvents();

    if ('ResizeObserver' in window) new ResizeObserver(() => this.schedule()).observe($('viewer'));
    else window.addEventListener('resize', () => this.schedule());
  },

  initHandoff() {
    if (typeof window.azuCreateHandoffDock !== 'function') return;
    const dock = window.azuCreateHandoffDock({ get title() { return azuT('img.image_cross_tool_handoff', '圖片跨工具傳遞'); } });
    this._handoffDock = dock;
    const h = typeof window.azuConsumeHandoff === 'function' ? window.azuConsumeHandoff('azu_image_tool') : null;
    if (!h) return;
    const targetDir = String(h.target_dir || '').trim();
    const items = Array.isArray(h.items) ? h.items : [];
    const previewItems = items.length ? items.slice(0, 6).concat(items.length > 6 ? [azuT('img.more', { p1: items.length - 6 }, '+{p1} 張')] : []) : (targetDir ? [targetDir] : []);
    if (typeof setStatus === 'function') {
      setStatus(targetDir ? azuT('img.received_folder_handoff_drag_images', { p1: targetDir }, '已接收來自其他工具的目錄交接：{p1}（可拖曳圖片至此裁切，或透過右下角面板交接回其他工具）') : azuT('img.received_image_handoff_from_another', '已接收來自其他工具的圖片交接'));
    }
    if (window.azuToast) window.azuToast(azuT('img.received_image_handoff_from_another', '已接收來自其他工具的圖片交接'));
    dock.setContext({
      title: items.length ? azuT('img.received_handoff_image_s', { p1: items.length }, '已接收交接（{p1} 張）') : azuT('img.image_cross_tool_handoff_2', '圖片跨工具交接'),
      summary: targetDir ? azuT('img.source_folder_send_back_to_other_med', { p1: targetDir }, '來源目錄：{p1}（裁切匯出後可一鍵送回其他媒體工具）') : azuT('img.after_cropping_and_exporting_send_ba', '裁切匯出後可一鍵送回其他媒體工具：'),
      items: previewItems,
      actions: window.azuBuildHandoffActions('azu_image_tool', { target_dir: targetDir, items }, [
        { label: azuT('common.shared.send_to_webp_converter', '送往 WebP 轉換'), target: 'azu_webp_converter', onClick: () => window.azuToast && window.azuToast(azuT('img.handed_off_to_webp_converter', '已交接至 WebP 轉換器')) },
        { label: azuT('common.shared.send_to_exif_inspector', '送往 EXIF 檢視'), target: 'azu_exif_inspector', onClick: () => window.azuToast && window.azuToast(azuT('img.handed_off_to_exif_inspector', '已交接至 EXIF 檢視器')) },
        { label: azuT('common.shared.send_to_media_pipeline', '送往媒體管線'), target: 'azu_media_pipeline', onClick: () => window.azuToast && window.azuToast(azuT('img.handed_off_to_media_publish_pipeline', '已交接至媒體發布管線')) },
      ]),
    });
  },

  init() {
    ThemeModule.init();
    PanelRouter.init();
    CropInteraction.init();
    this.bindEvents();
    this.update();
    this.initHandoff();
  }
};

App.init();

window.addEventListener('azu:langchange', () => { try { if (typeof App !== 'undefined' && App.update) App.update(); } catch (_) {} });
