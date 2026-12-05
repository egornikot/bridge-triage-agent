// Навигация: → ↓ Space / ← ↑, F — полный экран, T — сменить палитру (mono / enlaye), #3 — слайд 3.
// ?print — все слайды подряд (PDF и QA). ?theme=enlaye — палитра при открытии.
(() => {
  const root = document.documentElement, deck = document.getElementById('deck');
  const slides = [...deck.querySelectorAll('.slide')], params = new URLSearchParams(location.search);
  root.dataset.theme = params.get('theme') || localStorage.getItem('deck-theme') || 'mono';
  slides.forEach(s => s.querySelectorAll('[data-step]').forEach((el, i) => el.style.setProperty('--i', i)));
  if (params.has('print')) { root.classList.add('print'); slides.forEach(s => s.classList.add('active')); window.deckReady?.(); return; }
  const fit = () => deck.style.setProperty('--scale', Math.min(innerWidth / 1920, innerHeight / 1080));
  addEventListener('resize', fit); fit();
  let cur = -1;
  const go = (n) => {
    n = Math.max(0, Math.min(slides.length - 1, n)); if (n === cur) return;
    slides[cur]?.classList.remove('active'); slides[cur]?.querySelectorAll('video').forEach(v => v.pause());
    cur = n; const s = slides[cur]; s.classList.add('active');
    s.querySelectorAll('video').forEach(v => { v.currentTime = 0; v.play().catch(() => {}); });
    s.querySelectorAll('iframe[data-src]').forEach(f => { if (!f.src) f.src = f.dataset.src; });
    document.querySelector('.progress').style.setProperty('--p', ((cur + 1) / slides.length * 100) + '%');
    history.replaceState(null, '', location.search + '#' + (cur + 1));
    window.onSlide?.(s);
  };
  addEventListener('keydown', (e) => {
    if (['ArrowRight', 'ArrowDown', 'PageDown', ' ', 'Enter'].includes(e.key)) { e.preventDefault(); go(cur + 1); }
    else if (['ArrowLeft', 'ArrowUp', 'PageUp', 'Backspace'].includes(e.key)) { e.preventDefault(); go(cur - 1); }
    else if (e.key === 'Home') go(0); else if (e.key === 'End') go(slides.length - 1);
    else if (e.key === 'f' || e.key === 'F') document.fullscreenElement ? document.exitFullscreen() : root.requestFullscreen();
    else if (e.key === 't' || e.key === 'T') { root.dataset.theme = root.dataset.theme === 'mono' ? 'enlaye' : 'mono'; localStorage.setItem('deck-theme', root.dataset.theme); }
  });
  addEventListener('click', (e) => { if (!e.target.closest('a,button,iframe,.no-advance')) go(cur + 1); });
  addEventListener('hashchange', () => go((parseInt(location.hash.slice(1)) || 1) - 1));
  window.deckGo = go; window.deckCount = slides.length;
  go((parseInt(location.hash.slice(1)) || 1) - 1);
})();
