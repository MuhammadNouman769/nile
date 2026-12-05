/* Animated navigation: links and forms update the page without a hard reload.
   If anything is unusual, the browser's normal navigation takes over. */
(() => {
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const wait = ms => new Promise(r => setTimeout(r, calm ? 0 : ms));
  let busy = false;
  let currentPath = location.pathname + location.search;

  const make = (cls, html = '') => {
    const el = document.createElement('div'); el.className = cls; el.setAttribute('aria-hidden', 'true'); el.innerHTML = html;
    document.documentElement.append(el); return el;
  };
  const icons = (document.currentScript || {}).dataset || {};
  const veil = make('veil', '<svg viewBox="0 0 1440 120" preserveAspectRatio="none"><path d="M0 70C180 0 300 120 540 60S900 0 1080 70s270 20 360-20V120H0Z"/></svg><img alt="">');
  const bar = make('progress');

  function themeFor(path) {
    if (path.startsWith('/water') || path.includes('/products/aquanile')) return 'water';
    if (path.startsWith('/honey') || path.includes('/products/natural-honey')) return 'honey';
    return 'main';
  }

  function plain(url) {
    return url.origin !== location.origin || /^\/(django-admin|media|static)\//.test(url.pathname) || url.searchParams.has('export');
  }

  function toast(text, isError) {
    let box = document.querySelector('.messages');
    if (!box) { box = document.createElement('div'); box.className = 'messages'; box.setAttribute('role', 'status'); document.body.append(box); }
    const m = document.createElement('div'); m.className = 'msg' + (isError ? ' error' : ''); m.textContent = text; box.append(m);
    setTimeout(() => m.remove(), 5000);
  }

  async function getDocument(url, options) {
    const res = await fetch(url, { credentials: 'same-origin', ...options });
    const type = res.headers.get('content-type') || '';
    if (!res.ok || !type.includes('text/html')) throw Object.assign(new Error('bad response'), { status: res.status });
    return { res, doc: new DOMParser().parseFromString(await res.text(), 'text/html') };
  }

  function swap(doc) {
    doc.body.querySelectorAll('script:not([type="application/json"])').forEach(s => s.remove());
    document.title = doc.title;
    document.body.className = doc.body.className;
    document.body.replaceChildren(...doc.body.childNodes);
  }

  async function visit(url, { method = 'GET', body, push = true } = {}) {
    if (busy) return;
    busy = true;
    const samePage = url.pathname === location.pathname;
    const admin = document.body.classList.contains('admin');
    const wave = !samePage && !admin && !calm;
    const y = scrollY;
    bar.classList.add('on');
    if (wave) {
      const theme = themeFor(url.pathname);
      veil.querySelector('img').src = theme === 'honey' ? icons.honey : icons.water;
      veil.className = 'veil show ' + theme;
    } else document.body.classList.add('leaving');
    try {
      const [{ res, doc }] = await Promise.all([getDocument(url, { method, body }), wait(wave ? 480 : 180)]);
      // Public site and dashboard use different style sheets: load those normally.
      if (doc.body.classList.contains('admin') !== admin) { location.assign(res.url); return; }
      const final = new URL(res.url); final.hash = url.hash;
      swap(doc);
      if (push) history[final.pathname + final.search === currentPath ? 'replaceState' : 'pushState']({}, '', final);
      const stayed = final.pathname + final.search === currentPath;
      currentPath = final.pathname + final.search;
      const target = final.hash && document.getElementById(final.hash.slice(1));
      if (target) target.scrollIntoView({ behavior: 'instant' });
      else scrollTo({ top: stayed || (samePage && method === 'GET') ? y : 0, behavior: 'instant' });
      document.body.classList.add('entering');
      setTimeout(() => document.body.classList.remove('entering'), 600);
      window.initPage();
    } catch (err) {
      if (method === 'GET') { location.assign(url); return; }
      // Never resend a POST by itself: it could create a second order or payment.
      toast('That did not complete. Check the page before trying again.', true);
    } finally {
      document.body.classList.remove('leaving');
      if (veil.classList.contains('show')) { veil.classList.add('out'); setTimeout(() => { veil.className = 'veil'; }, 520); }
      bar.classList.remove('on');
      busy = false;
    }
  }

  // Add to cart: stay where you are, fly the product into the cart.
  async function addToCart(form, button) {
    const art = form.closest('.product')?.querySelector('.art img') || document.getElementById('main-image');
    const cart = document.querySelector('.cart-link');
    button.disabled = true; button.classList.add('loading');
    try {
      const { doc } = await getDocument(new URL(form.getAttribute('action'), location.href), { method: 'POST', body: new FormData(form) });
      if (art && cart && !calm) {
        const from = art.getBoundingClientRect(), to = cart.getBoundingClientRect(), ghost = art.cloneNode();
        ghost.className = 'fly';
        Object.assign(ghost.style, { left: from.left + 'px', top: from.top + 'px', width: from.width + 'px', height: from.height + 'px' });
        document.documentElement.append(ghost);
        await ghost.animate([
          { transform: 'none', opacity: 1 },
          { transform: `translate(${(to.left - from.left) * .5}px, ${(to.top - from.top) - 80}px) scale(.55) rotate(12deg)`, opacity: .95, offset: .6 },
          { transform: `translate(${to.left + to.width / 2 - from.left - from.width / 2}px, ${to.top + to.height / 2 - from.top - from.height / 2}px) scale(.08)`, opacity: .3 }
        ], { duration: 750, easing: 'cubic-bezier(.4,.1,.3,1)' }).finished;
        ghost.remove();
      }
      const fresh = doc.querySelector('.cart-link');
      if (fresh && cart) { cart.textContent = fresh.textContent; cart.classList.remove('bump'); void cart.offsetWidth; cart.classList.add('bump'); }
      doc.querySelectorAll('.messages .msg').forEach(m => toast(m.textContent.trim(), m.classList.contains('error')));
      button.textContent = 'Added ✓';
      setTimeout(() => { button.textContent = button.dataset.label; }, 1400);
    } catch (err) {
      toast('Could not add the item. Refresh the page and check your cart.', true);
    } finally {
      button.disabled = false; button.classList.remove('loading');
    }
  }

  document.addEventListener('click', e => {
    const a = e.target.closest('a[href]');
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey ||
        a.target || a.hasAttribute('download') || a.hasAttribute('data-full')) return;
    const url = new URL(a.href, location.href);
    if (plain(url) || !/^https?:$/.test(url.protocol)) return;
    if (url.hash && url.pathname === location.pathname && url.search === location.search) return;
    e.preventDefault();
    visit(url);
  });

  document.addEventListener('submit', e => {
    const form = e.target, button = e.submitter;
    if (form.dataset.confirm && !confirm(form.dataset.confirm)) { e.preventDefault(); return; }
    // getAttribute: a field named "action" would otherwise hide form.action
    const url = new URL(form.getAttribute('action') || location.href, location.href);
    if (!form.getAttribute('action')) url.hash = '';
    const method = (form.getAttribute('method') || 'GET').toUpperCase();
    if (form.hasAttribute('data-full') || form.target || plain(url)) return;
    e.preventDefault();
    if (method === 'POST' && /^\/shop\/cart\/(add|bundle)\//.test(url.pathname) && button) {
      button.dataset.label ||= button.textContent;
      if (!button.disabled) addToCart(form, button);
      return;
    }
    const data = new FormData(form, button);
    if (method === 'GET') {
      url.search = new URLSearchParams(data).toString();
      visit(url);
    } else {
      button?.classList.add('loading');
      const multipart = form.enctype === 'multipart/form-data';
      visit(url, { method, body: multipart ? data : new URLSearchParams(data) });
    }
  });

  addEventListener('popstate', () => {
    if (location.pathname + location.search === currentPath) return;
    visit(new URL(location.href), { push: false });
  });
})();
