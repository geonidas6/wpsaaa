(() => {
  if (window.parent === window) return;
  const origin = 'https://wpsass.it-sefako.com';
  let token = '';
  let selecting = false;
  let markers = [];
  const overlay = document.createElement('div');
  const badges = document.createElement('div');
  for (const layer of [overlay, badges]) {
    layer.setAttribute('aria-hidden', 'true');
    layer.style.cssText = 'position:fixed;pointer-events:none;z-index:2147483646;';
  }
  overlay.style.cssText += 'display:none;border:2px solid #087c70;background:rgba(8,124,112,.14);border-radius:5px;box-shadow:0 0 0 3px #fff8;box-sizing:border-box;';
  overlay.setAttribute('data-wpsass-select-outline', '');
  const outlineLabel = document.createElement('span');
  outlineLabel.style.cssText = 'position:absolute;left:0;bottom:100%;padding:4px 7px;background:#087c70;color:#fff;border-radius:5px 5px 0 0;font:700 11px system-ui;white-space:nowrap;';
  overlay.append(outlineLabel);
  badges.style.cssText += 'inset:0;';
  const send = (type, extra = {}) => token && parent.postMessage({ type, token, ...extra }, origin);
  const page = () => location.pathname;
  const clean = (value, length) => String(value || '').replace(/\s+/g, ' ').trim().slice(0, length);
  const elementFor = (node) => {
    if (!(node instanceof Element) || node.closest('#wpadminbar')) return null;
    if (node.closest('[data-wpsass-select-outline]')) return null;
    if (node.matches('path,use,svg,i,b,strong,em,u,small')) {
      return node.closest('a,button,h1,h2,h3,h4,h5,h6,p,li,blockquote,figure') || node.parentElement;
    }
    return node;
  };
  const selectorFor = (element) => {
    if (element.id && window.CSS?.escape) return `#${CSS.escape(element.id)}`;
    const parts = [];
    for (let node = element; node && node !== document.body && parts.length < 12; node = node.parentElement) {
      if (node.id && window.CSS?.escape) { parts.unshift(`#${CSS.escape(node.id)}`); break; }
      const elementorId = node.getAttribute('data-id');
      if (node.classList.contains('elementor-element') && elementorId && /^[a-zA-Z0-9_-]+$/.test(elementorId)) {
        parts.unshift(`.elementor-element[data-id="${elementorId}"]`);
        break;
      }
      const siblings = node.parentElement ? [...node.parentElement.children].filter(item => item.tagName === node.tagName) : [];
      const position = siblings.length > 1 ? `:nth-of-type(${siblings.indexOf(node) + 1})` : '';
      parts.unshift(node.tagName.toLowerCase() + position);
    }
    return parts.join(' > ');
  };
  const draw = (element) => {
    if (!selecting || !element) { overlay.style.display = 'none'; return; }
    const rect = element.getBoundingClientRect();
    outlineLabel.textContent = ({h1:'Titre',h2:'Titre',h3:'Titre',p:'Texte',a:'Lien',button:'Bouton',img:'Image',section:'Section'})[element.tagName.toLowerCase()] || element.tagName.toLowerCase();
    Object.assign(overlay.style, { display: 'block', left: `${rect.left}px`, top: `${rect.top}px`, width: `${rect.width}px`, height: `${rect.height}px` });
  };
  const render = () => {
    badges.replaceChildren();
    markers.forEach((item, index) => {
      if (item.page !== page()) return;
      let element;
      try { element = document.querySelector(item.selector); } catch { return; }
      if (!element) return;
      const rect = element.getBoundingClientRect();
      const badge = document.createElement('span');
      badge.textContent = String(index + 1);
      badge.style.cssText = `position:absolute;left:${Math.max(4, rect.left + 4)}px;top:${Math.max(4, rect.top + 4)}px;min-width:24px;height:24px;padding:0 4px;border-radius:20px;display:grid;place-items:center;background:#087c70;color:white;border:2px solid white;font:bold 12px system-ui;box-shadow:0 2px 8px #0005;`;
      badges.append(badge);
    });
  };
  document.addEventListener('pointermove', (event) => { if (selecting) draw(elementFor(event.target)); }, true);
  document.addEventListener('click', (event) => {
    if (!selecting) return;
    const element = elementFor(event.target);
    if (!element || element === document.body || element === document.documentElement) return;
    event.preventDefault(); event.stopImmediatePropagation();
    const sensitive = element.closest('input,textarea,select,[contenteditable], [type="password"]');
    const data = {
      page: clean(page(), 2048), selector: clean(selectorFor(element), 500),
      elementor_id: clean(element.closest('[data-id].elementor-element')?.getAttribute('data-id'), 80),
      tag: element.tagName.toLowerCase(), text: sensitive ? '' : clean(element.textContent, 180),
    };
    selecting = false; document.documentElement.style.cursor = ''; draw(null);
    send('wpsass:target', { target: data });
  }, true);
  document.addEventListener('keydown', (event) => {
    if (selecting && event.key === 'Escape') {
      selecting = false; document.documentElement.style.cursor = ''; draw(null); send('wpsass:cancel');
    }
  }, true);
  window.addEventListener('scroll', () => { draw(null); render(); }, true);
  window.addEventListener('resize', render);
  window.addEventListener('message', (event) => {
    if (event.source !== parent || event.origin !== origin || !event.data || typeof event.data.token !== 'string' || event.data.token.length > 100) return;
    token = event.data.token;
    if (event.data.type === 'wpsass:ping') send('wpsass:ready', { page: page() });
    if (event.data.type === 'wpsass:select') {
      selecting = Boolean(event.data.enabled); document.documentElement.style.cursor = selecting ? 'crosshair' : ''; draw(null);
    }
    if (event.data.type === 'wpsass:markers') { markers = Array.isArray(event.data.targets) ? event.data.targets.slice(0, 5) : []; render(); }
  });
  const mount = () => { document.body.append(overlay, badges); };
  if (document.body) mount(); else document.addEventListener('DOMContentLoaded', mount, { once: true });
})();
