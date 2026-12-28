(() => {
  const menu = document.querySelector('.view-switch');
  const links = [...menu.querySelectorAll('a')];
  function show() {
    const target = document.getElementById(location.hash.slice(1));
    const active = links.find(a => document.querySelector(a.hash)?.contains(target)) || links[0];
    for (const link of links) {
      const section = document.querySelector(link.hash);
      if (!section) continue;
      section.hidden = link !== active;
      if (link === active) link.setAttribute('aria-current','page');
      else link.removeAttribute('aria-current');
    }
    requestAnimationFrame(() => {
      document.querySelectorAll('.energy canvas').forEach(c => {
        if (c.offsetWidth) window.Chart?.getChart(c)?.resize();
      });
    });
  }
  window.addEventListener('hashchange',show);
  document.querySelector('.energy').addEventListener('click', e => {
    const link = e.target.closest('a');
    if (!link || !link.getAttribute('href')?.startsWith('#') || !links.some(a=>a.hash===link.hash) || e.ctrlKey || e.metaKey) return;
    if (!menu.contains(link)) menu.scrollIntoView({block:'start'});
    e.preventDefault();
    if (location.hash !== link.hash) history.pushState(null,'',link.hash);
    show();
  });
  show();
})();
