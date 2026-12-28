(() => {
  const page = document.querySelector('.proof-page');
  const viewport = page.parentElement;
  const caption = document.getElementById('proof-caption');
  const marks = [...page.querySelectorAll('[data-source]')];
  let zoom = 1;
  let active;
  function center() {
    if (!active) return;
    viewport.scrollTo({left: active.offsetLeft + (active.offsetWidth - viewport.clientWidth)/2,
                       top: active.offsetTop + (active.offsetHeight - viewport.clientHeight)/2});
  }
  function resize(level) {
    zoom = Math.max(1, Math.min(4, level));
    page.style.width = (100 * zoom) + '%';
    center();
  }
  document.getElementById('smaller').onclick = () => resize(zoom - .5);
  document.getElementById('bigger').onclick = () => resize(zoom + .5);
  document.getElementById('fit').onclick = () => {resize(1); viewport.scrollTo(0,0);};
  function select(field) {
    active = marks.find(mark => mark.dataset.source === field.id);
    marks.forEach(mark => mark.classList.toggle('selected', mark === active));
    caption.textContent = active ? 'Source / ' + active.title : 'No unique source region. Check the bill manually.';
    center();
  }
  document.querySelectorAll('.review-form input[id], [data-register]').forEach(field => {
    field.addEventListener('focus', () => select(field));
    if (field.hasAttribute('data-register')) field.onclick = () => select(field);
  });
  marks.forEach(mark => {
    mark.onclick = () => {
      const field = document.getElementById(mark.dataset.source);
      if (field) {
        field.focus({preventScroll:true});
        field.scrollIntoView({block:'center'});
      }
    };
  });
  const img = page.querySelector('img');
  function unavailable() {
    viewport.hidden = true;
    caption.textContent = 'Preview unavailable. Upload again to refresh the preview.';
  }
  img.addEventListener('error', unavailable);
  if (img.complete && !img.naturalWidth) unavailable();
})();
