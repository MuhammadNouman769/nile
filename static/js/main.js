/* Page behaviour. initPage() runs on first load and again after every animated page change. */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  document.documentElement.classList.add('js');

  let timers = [], observer = null;
  const every = (fn, ms) => timers.push(setInterval(fn, ms));

  // ---------- delegated events (bound once) ----------
  document.addEventListener('click', e => {
    const t = e.target.closest('button, .btn, .chip');
    if (t && !calm) {                      // press ripple on every button
      const r = document.createElement('span');
      r.className = 'tap'; r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px';
      document.documentElement.append(r); setTimeout(() => r.remove(), 600);
    }
    const menu = e.target.closest('.menu-btn');
    if (menu) menu.setAttribute('aria-expanded', $('#nav').classList.toggle('open'));
    const thumb = e.target.closest('.thumbs button');
    if (thumb) {
      const img = $('#main-image'); img.classList.add('swap');
      setTimeout(() => { img.src = thumb.dataset.src; img.classList.remove('swap'); }, calm ? 0 : 200);
    }
    const stage = e.target.closest('.stage');
    if (stage) light(Number(stage.dataset.step));
    const jar = e.target.closest('[data-jar]');
    if (jar) {
      $$('[data-jar]').forEach(x => x.classList.toggle('on', x === jar));
      const a = $('#jar-answer'); a.textContent = 'We suggest the ' + jar.dataset.jar + ' jar.';
      a.classList.remove('pop'); void a.offsetWidth; a.classList.add('pop');
    }
    if (e.target.closest('#pour-btn')) {
      const p = $('#pour'); p.classList.remove('go'); void p.offsetWidth; p.classList.add('go');
      const box = $('#viewer'); box.classList.remove('splash'); void box.offsetWidth; box.classList.add('splash');
    }
  });

  document.addEventListener('input', e => {
    if (e.target.id === 'faq-search') {
      const q = e.target.value.toLowerCase(); let shown = 0;
      $$('.faq').forEach(f => { f.hidden = !f.textContent.toLowerCase().includes(q); shown += !f.hidden; });
      $('#faq-none').hidden = shown > 0;
    }
  });

  let lastTrail = 0;
  document.addEventListener('pointermove', e => {
    if (calm || e.pointerType !== 'mouse' || Date.now() - lastTrail < 90) return;
    const kind = e.target.closest?.('.ripple-zone') ? 'water' : e.target.closest?.('.drip-zone') ? 'honey' : null;
    if (!kind) return;
    lastTrail = Date.now();
    const dot = document.createElement('span');
    dot.className = 'trail ' + kind; dot.style.left = e.clientX + 'px'; dot.style.top = e.clientY + 'px';
    document.documentElement.append(dot); setTimeout(() => dot.remove(), 900);
  });

  function light(n) {
    const stages = $$('.stage'), drop = $('#drop');
    if (!stages.length || !drop) return;
    stages.forEach((s, i) => s.classList.toggle('on', i === n));
    drop.style.left = (stages.length > 1 ? n / (stages.length - 1) * 100 : 0) + '%';
  }
  addEventListener('scroll', () => {
    const list = $('.stages'); if (!list) return;
    const box = list.getBoundingClientRect(), count = $$('.stage').length;
    const done = Math.min(1, Math.max(0, (innerHeight * .75 - box.top) / box.height));
    light(Math.min(count - 1, Math.floor(done * count)));
  }, { passive: true });

  // ---------- helpers ----------
  function countUp(el) {
    const end = Number(el.dataset.count);
    if (calm || !Number.isFinite(end)) return;
    const final = el.textContent, begin = performance.now();
    const step = now => {
      const p = Math.min(1, (now - begin) / 900);
      el.textContent = p < 1 ? 'Rs ' + Math.round(end * (1 - Math.pow(1 - p, 3))).toLocaleString('en-US') : final;
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  function toasts() {
    $$('.messages .msg').forEach((m, i) => {
      if (!m.classList.contains('error')) setTimeout(() => { m.classList.add('bye'); setTimeout(() => m.remove(), 400); }, 4500 + i * 400);
    });
  }

  function reveal() {
    observer?.disconnect();
    if (calm || !('IntersectionObserver' in window)) return;
    observer = new IntersectionObserver(entries => entries.forEach(en => {
      if (en.isIntersecting) { en.target.classList.add('in'); observer.unobserve(en.target); }
    }), { threshold: .08 });
    $$('main .card, main .panel, main h2, main .slide, main .bulk, main .finder, main .hexes li, main .arches .product').forEach(el => {
      el.classList.add('reveal');
      el.style.setProperty('--delay', ([...el.parentElement.children].indexOf(el) % 6) * 70 + 'ms');
      observer.observe(el);
    });
  }

  function view360() {
    const data = $('#frames'); if (!data) return;
    const frames = JSON.parse(data.textContent), img = $('#main-image'), view = $('#viewer');
    let x = null, index = 0;
    frames.forEach(src => { new Image().src = src; });
    img.src = frames[0]; view.style.cursor = 'grab';
    view.addEventListener('pointerdown', e => { x = e.clientX; view.setPointerCapture(e.pointerId); });
    view.addEventListener('pointerup', () => { x = null; });
    view.addEventListener('pointermove', e => {
      if (x === null || Math.abs(e.clientX - x) < 14) return;
      index = (index + (e.clientX > x ? 1 : -1) + frames.length) % frames.length;
      x = e.clientX; img.src = frames[index];
    });
  }


  // ---------- live creatures: honey bees on honey areas, fish and waves on water areas ----------
  const BEE = '<svg viewBox="0 0 48 40" aria-hidden="true"><ellipse class="wing w1" cx="19" cy="9" rx="9" ry="6" /><ellipse class="wing w2" cx="29" cy="9" rx="9" ry="6" /><ellipse cx="24" cy="24" rx="14" ry="10" fill="#f5b52e"/><path d="M19 15v18M26 14v20M32 16v16" stroke="#3d1f02" stroke-width="4.5" stroke-linecap="round"/><circle cx="40" cy="22" r="5.5" fill="#3d1f02"/><circle cx="41.5" cy="20.5" r="1.3" fill="#fff"/><path d="M4 24l-3 2" stroke="#3d1f02" stroke-width="2.5" stroke-linecap="round"/></svg>';
  const FISH_COLORS = [['#0ea5e9', '#38bdf8'], ['#f97316', '#fdba74'], ['#14b8a6', '#5eead4'], ['#6366f1', '#a5b4fc'], ['#eab308', '#fde047']];
  const FISH = '<svg viewBox="0 0 60 32" aria-hidden="true"><path class="tail" d="M14 16L1 4v24z" fill="#38bdf8"/><path d="M13 16C20 3 40 2 53 14c1 1 1 3 0 4C40 30 20 29 13 16z" fill="#0ea5e9"/><path d="M26 6c5-3 11-3 14 0" stroke="#0369a1" stroke-width="2" fill="none" stroke-linecap="round"/><circle cx="45" cy="13" r="2.4" fill="#fff"/><circle cx="45.6" cy="13" r="1.1" fill="#0b1f33"/></svg>';
  let actors = [], frame = 0, lastTick = 0;

  function addCreatures(host, kind, count) {
    if (calm || $('.creatures', host)) return;
    const layer = document.createElement('div');
    layer.className = 'creatures ' + kind; layer.setAttribute('aria-hidden', 'true');
    host.append(layer);
    const mouse = { x: 0, y: 0, on: false };
    const point = e => {
      const r = host.getBoundingClientRect();
      mouse.x = e.clientX - r.left; mouse.y = e.clientY - r.top; mouse.on = true;
    };
    host.addEventListener('pointermove', point);
    host.addEventListener('pointerdown', point);   // a tap on a phone calls them too
    host.addEventListener('pointerleave', () => { mouse.on = false; });
    const small = host.clientWidth < 700;
    for (let i = 0; i < count; i++) {
      const el = document.createElement('span');
      el.className = 'creature';
      const tone = FISH_COLORS[i % FISH_COLORS.length];
      el.innerHTML = kind === 'bees' ? BEE : FISH.replace('#0ea5e9', tone[0]).replace('#38bdf8', tone[1]);
      const size = (kind === 'bees' ? 44 : 44) * (small ? .8 : 1) * (.75 + Math.random() * .5);
      el.style.width = size + 'px';
      layer.append(el);
      const W = host.clientWidth, H = host.clientHeight;
      actors.push({
        el, host, kind, mouse, size, i,
        x: Math.random() * W, y: kind === 'fish' ? H * (.45 + Math.random() * .45) : Math.random() * H,
        tx: Math.random() * W, ty: Math.random() * H, vx: 0, vy: 0,
        speed: kind === 'bees' ? 90 + Math.random() * 60 : 28 + Math.random() * 30,
        phase: Math.random() * 6.28, wait: 0, facing: 1
      });
    }
  }

  function tick(now) {
    frame = requestAnimationFrame(tick);
    const dt = Math.min(.05, (now - (lastTick || now)) / 1000); lastTick = now;
    actors = actors.filter(a => a.el.isConnected);
    for (const a of actors) {
      const W = a.host.clientWidth, H = a.host.clientHeight, m = a.mouse;
      a.phase += dt * (a.kind === 'bees' ? 9 : 2.5);
      if (a.kind === 'bees') {
        // Curious: orbit the cursor while it is over the area, otherwise wander between random spots.
        if (m.on) {
          const ang = a.phase * .35 + a.i * 1.7;
          a.tx = m.x + Math.cos(ang) * (46 + a.i * 9); a.ty = m.y + Math.sin(ang) * (30 + a.i * 7);
        } else if (Math.hypot(a.tx - a.x, a.ty - a.y) < 24 || (a.wait -= dt) < -6) {
          a.tx = Math.random() * W; a.ty = Math.random() * H; a.wait = 0;
        }
      } else {
        // Fish follow the cursor as a loose school; otherwise they glide from side to side.
        if (m.on) {
          const ang = a.phase * .3 + a.i * 2.4;
          a.tx = m.x + Math.cos(ang) * (38 + a.i * 11); a.ty = m.y + Math.sin(ang) * (24 + a.i * 8);
        } else if (Math.abs(a.tx - a.x) < 30) {
          a.tx = a.x < W / 2 ? W * (.6 + Math.random() * .4) : W * Math.random() * .4; a.ty = H * (.45 + Math.random() * .48);
        }
        a.tx = Math.max(10, Math.min(W - 10, a.tx)); a.ty = Math.max(20, Math.min(H - 20, a.ty));
      }
      const dx = a.tx - a.x, dy = a.ty - a.y, d = Math.hypot(dx, dy) || 1;
      const boost = m.on ? (a.kind === 'fish' ? 3.6 : 2.4) : 1;
      a.vx += ((dx / d) * a.speed * boost - a.vx) * Math.min(1, dt * 3);
      a.vy += ((dy / d) * a.speed * boost - a.vy) * Math.min(1, dt * 3);
      a.x += a.vx * dt; a.y += a.vy * dt;
      const bob = a.kind === 'bees' ? Math.sin(a.phase * .8) * 7 : Math.sin(a.phase) * 4;
      if (Math.abs(a.vx) > 6) a.facing = a.vx > 0 ? 1 : -1;
      const tilt = Math.max(-25, Math.min(25, a.vy * .25)) * a.facing;
      a.el.style.transform = `translate(${a.x - a.size / 2}px,${a.y - a.size / 2 + bob}px) scaleX(${a.facing}) rotate(${tilt}deg)`;
    }
    if (!actors.length) { cancelAnimationFrame(frame); frame = 0; lastTick = 0; }
  }

  function waves(host) {
    if ($('.waves', host)) return;
    const w = document.createElement('div'); w.className = 'waves'; w.setAttribute('aria-hidden', 'true');
    const path = 'M0 40C120 10 240 70 360 40S600 10 720 40V80H0z';
    w.innerHTML = ['back', 'mid', 'front'].map(c => `<svg class="wave ${c}" viewBox="0 0 720 80" preserveAspectRatio="none"><path d="${path}"/></svg>`).join('');
    host.prepend(w);
  }

  function liveScenes() {
    cancelAnimationFrame(frame); frame = 0; actors = []; lastTick = 0;
    $$('.honey-hero, .story-hero').forEach(h => addCreatures(h, 'bees', 9));
    $$('.panel-honey').forEach(h => addCreatures(h, 'bees', 6));
    $$('.water-hero').forEach(h => { waves(h); addCreatures(h, 'fish', 9); });
    $$('.panel-water').forEach(h => { waves(h); addCreatures(h, 'fish', 6); });
    if (actors.length && !calm) frame = requestAnimationFrame(tick);
  }

  // Cursor interactions on water: ripple rings on product art, bubbles burst when touched.
  let lastRing = 0;
  document.addEventListener('pointermove', e => {
    if (calm || e.pointerType !== 'mouse') return;
    const art = e.target.closest?.('.product.water .art, .stage-box.water');
    if (art && Date.now() - lastRing > 220) {
      lastRing = Date.now();
      const r = document.createElement('span'); r.className = 'ring';
      r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px';
      document.documentElement.append(r); setTimeout(() => r.remove(), 1100);
    }
    const hero = e.target.closest?.('.water-hero, .panel-water');
    if (hero) $$('.bubble:not(.burst)', hero).forEach(b => {
      const r = b.getBoundingClientRect();
      if (Math.hypot(r.left + r.width / 2 - e.clientX, r.top + r.height / 2 - e.clientY) < 26) {
        b.classList.add('burst'); setTimeout(() => b.classList.remove('burst'), 2500);
      }
    });
  });

  window.initPage = () => {
    timers.forEach(clearInterval); timers = [];
    const slides = $$('.slider .slide');
    if (slides.length > 1 && !calm) {
      let i = 0;
      every(() => { slides[i].hidden = true; i = (i + 1) % slides.length; slides[i].hidden = false; }, 5000);
    }
    $$('.countdown').forEach(box => {
      const end = new Date(box.dataset.end).getTime();
      const tick = () => {
        const s = Math.max(0, Math.floor((end - Date.now()) / 1000));
        const parts = { d: Math.floor(s / 86400), h: Math.floor(s / 3600) % 24, m: Math.floor(s / 60) % 60, s: s % 60 };
        Object.entries(parts).forEach(([k, v]) => {
          const el = $(`[data-${k}]`, box), text = String(v).padStart(2, '0');
          if (el.textContent !== text) { el.textContent = text; el.classList.remove('flip'); void el.offsetWidth; el.classList.add('flip'); }
        });
      };
      tick(); every(tick, 1000);
    });
    // Rising bubbles on water heroes
    $$('.water-hero, .panel-water').forEach(hero => {
      if (calm || $('.bubble', hero)) return;
      for (let i = 0; i < 10; i++) {
        const b = document.createElement('i'); b.className = 'bubble'; b.setAttribute('aria-hidden', 'true');
        b.style.cssText = `left:${5 + i * 9.5}%;--s:${7 + (i * 5) % 15}px;animation-duration:${5 + i % 4}s;animation-delay:${(i * .7) % 4}s`;
        hero.append(b);
      }
    });
    liveScenes();
    light(0);
    view360();
    $$('[data-count]').forEach(countUp);
    reveal();
    toasts();
  };
  window.initPage();
})();
