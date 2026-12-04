(function(){
  const tabs = document.getElementById('tabs');
  const sheet = document.getElementById('sheet');
  /* Shelf width = width of the dead strip on the left of the render.
     If you re-render the table with a different strip, change these three numbers. */
  const STRIP_PX = 290, RENDER_W = 2560, RENDER_H = 1440;

  /* SECRETS: a category stays hidden until every page of another subcategory
     has been read.
       after  = id of the subcategory that has to be fully read (the "???" one is "page")
       reveal = id of the basket OR subcategory that appears (the ids are in pages.js)
     Add more lines for more secrets. Progress is remembered in the browser.
     To test: add ?unlock to the address. To start over: add ?reset. */
  const UNLOCKS = [
    { after: 'page', reveal: 'consummatio' }
  ];
  const STORE = 'mutum-divini-read';
  const params = new URLSearchParams(location.search);
  if (params.has('reset')) { try { localStorage.removeItem(STORE); } catch(e){} }
  const READ = new Set();
  try { JSON.parse(localStorage.getItem(STORE) || '[]').forEach(id => READ.add(id)); } catch(e){}
  const saveRead = () => { try { localStorage.setItem(STORE, JSON.stringify([...READ])); } catch(e){} };
  const groups = {};

  // build baskets
  const baskets = {};
  BASKETS.forEach(b => {
    const el = document.createElement('div');
    el.className = 'basket';
    el.dataset.id = b.id;
    el.innerHTML =
      '<button class="basket-btn" aria-expanded="false">' +
        '<div class="rods"></div>' +
        '<div class="wicker"><span class="plaque"></span></div>' +
      '</button>' +
      '<div class="basket-items"></div>';
    el.querySelector('.plaque').textContent = b.label;
    el.querySelector('.basket-btn').addEventListener('click', () => toggle(b.id));
    tabs.appendChild(el);
    baskets[b.id] = el;
  });

  // fill baskets: loose pages first, then each subcategory as a collapsible group
  PAGES.forEach(p => {
    p._basket = (baskets[p.basket] ? p.basket : BASKETS[0].id);
  });
  function setSub(g, v){
    g.dataset.open = v ? 'true' : 'false';
    g.querySelector('.grp-btn').setAttribute('aria-expanded', v ? 'true' : 'false');
  }
  BASKETS.forEach(b => {
    const el = baskets[b.id];
    const list = el.querySelector('.basket-items');
    const rods = el.querySelector('.rods');
    const mine = PAGES.filter(p => p._basket === b.id);
    const subs = (b.subs || []).filter(s => mine.some(p => p.sub === s.id));
    const addPage = (p, into, group) => {
      const t = document.createElement('button');
      t.className = 'tab ' + p.type;
      t.textContent = p.title;
      t.dataset.id = p.id;
      t.addEventListener('click', () => show(p.id));
      into.appendChild(t);
      const r = document.createElement('span');
      r.className = 'rod ' + p.type;
      rods.appendChild(r);
      p._rod = r;
      p._sub = group || null;
    };
    mine.filter(p => !subs.some(s => s.id === p.sub)).forEach(p => addPage(p, list));
    subs.forEach(s => {
      const g = document.createElement('div');
      g.className = 'grp';
      g.dataset.open = 'false';
      g.innerHTML = '<button class="grp-btn" aria-expanded="false"></button><div class="grp-items"></div>';
      g.querySelector('.grp-btn').textContent = s.label;
      g.querySelector('.grp-btn').addEventListener('click', () => {
        setSub(g, g.dataset.open !== 'true');
        measure();
      });
      list.appendChild(g);
      groups[s.id] = g;
      const into = g.querySelector('.grp-items');
      mine.filter(p => p.sub === s.id).forEach(p => addPage(p, into, g));
    });
  });

  // bring a rack into view when its list is longer than the shelf
  function reveal(el, smooth){
    try { el.scrollIntoView({ block: 'start', behavior: smooth ? 'smooth' : 'auto' }); } catch(e){}
  }
  function toggle(id){
    const open = baskets[id].dataset.open !== 'true';
    Object.values(baskets).forEach(el => setOpen(el, false));
    setOpen(baskets[id], open);
    measure();
    if (open) reveal(baskets[id], true);
  }
  function setOpen(el, v){
    el.dataset.open = v ? 'true' : 'false';
    el.querySelector('.basket-btn').setAttribute('aria-expanded', v ? 'true' : 'false');
  }

  // secrets: which categories are hidden, and which pages are therefore out of reach
  const unlockAll = params.has('unlock');
  const isDone = u => {
    const need = PAGES.filter(p => p.sub === u.after);
    return need.length > 0 && need.every(p => READ.has(p.id));
  };
  const isOpenNow = u => unlockAll || isDone(u);
  const isLocked = p => UNLOCKS.some(u => !isOpenNow(u) && (p.basket === u.reveal || p.sub === u.reveal));
  function applyLocks(animate){
    UNLOCKS.forEach(u => {
      const el = baskets[u.reveal] || groups[u.reveal];
      if (!el) return;
      const wasHidden = el.hidden;
      el.hidden = !isOpenNow(u);
      if (animate && wasHidden && !el.hidden) {
        el.classList.add('revealed');
        setTimeout(() => el.classList.remove('revealed'), 3200);
        measure();
      }
    });
  }
  applyLocks(false);

  const HAS_TITLE = typeof TITLE !== 'undefined' && TITLE && TITLE.title;
  const titlecard = document.getElementById('titlecard');
  const main = document.getElementById('main');

  function paint(p){
  sheet.className = 'sheet ' + p.type;
  sheet.innerHTML =
    '<div class="sheet-content">' +
      '<h1>' + p.title + '</h1>' +
      (p.subtitle ? '<p class="sub">' + p.subtitle + '</p>' : '') +
      p.body +
      (p.foot ? '<p class="foot">' + p.foot + '</p>' : '') +
    '</div>';
  sheet.scrollTop = 0;
  void sheet.offsetWidth;
  sheet.classList.add('swap');
}

  function showTitle(push = true){
    titlecard.innerHTML = '<h1>' + TITLE.title + '</h1>' +
      (TITLE.subtitle ? '<p>' + TITLE.subtitle + '</p>' : '');
    titlecard.hidden = false;
    main.classList.add('is-title');
    if (TITLE.card) paint(TITLE.card); else { sheet.className = 'sheet'; sheet.innerHTML = ''; }
    tabs.querySelectorAll('.tab').forEach(t => t.setAttribute('aria-current', 'false'));
    PAGES.forEach(q => q._rod.classList.remove('is-current'));
    Object.values(baskets).forEach(el => setOpen(el, false));
    measure();
    if (push) { try { history.replaceState(null, '', location.pathname + location.search); } catch(e){} }
  }

  function show(id, push = true){
    if (!id && HAS_TITLE) return showTitle(push);
    const p = PAGES.find(x => x.id === id && !isLocked(x));
    if (!p) { if (id && HAS_TITLE) return showTitle(push); }
    return showPage(p || PAGES.find(x => !isLocked(x)), push);
  }

  function showPage(p, push){
    titlecard.hidden = true;
    main.classList.remove('is-title');
    paint(p);
    if (!READ.has(p.id)) { READ.add(p.id); saveRead(); applyLocks(true); }
    PAGES.forEach(q => q._rod.classList.toggle('is-current', q === p));
    if (p._sub) setSub(p._sub, true);
    tabs.querySelectorAll('.tab').forEach(t =>
      t.setAttribute('aria-current', t.dataset.id === p.id ? 'true' : 'false'));
    Object.values(baskets).forEach(el => setOpen(el, el.dataset.id === p._basket));
    measure();
    if (push) { try { history.replaceState(null, '', '#' + p.id); } catch(e){} }
  }

  show(location.hash.slice(1) || (HAS_TITLE ? '' : PAGES[0].id), false);
  const startPage = PAGES.find(x => x.id === location.hash.slice(1));
  if (startPage && !startPage._rod.closest('[hidden]')) reveal(baskets[startPage._basket], false);
  addEventListener('hashchange', () => show(location.hash.slice(1), false));

  // back to the title: press Esc, or click the bare table
  addEventListener('keydown', e => { if (e.key === 'Escape' && HAS_TITLE) showTitle(); });
  document.querySelector('.stage').addEventListener('click', e => {
    if (HAS_TITLE && (e.target === e.currentTarget || e.target === main)) showTitle();
  });

  function measure(){
    const root = document.documentElement.style;
    if (innerWidth <= 760) {
      root.setProperty('--strip','0px');
      root.setProperty('--shelf-h', tabs.offsetHeight + 'px');
      return;
    }
    const scale = Math.max(innerWidth / RENDER_W, innerHeight / RENDER_H);
    root.setProperty('--strip', (STRIP_PX * scale) + 'px');
  }
  measure(); addEventListener('resize', measure);
})();
