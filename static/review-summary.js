
(() => {
  const form = document.querySelector('.review-form');
  const next = document.getElementById('next-check');
  let last;
  next.onclick = () => {
    const fields = [...form.querySelectorAll('.review-input-card input')].filter(el => !el.value);
    last = fields[(fields.indexOf(last)+1) % fields.length] || document.getElementById('confirm_review');
    last.focus({preventScroll:true});
    last.scrollIntoView({block:'center'});
  };
  const payable = form.elements.payable_amount;
  const total = document.getElementById('live-payable');
  const status = document.getElementById('live-match');
  const amount = new Intl.NumberFormat('en-PK',{minimumFractionDigits:2,maximumFractionDigits:2});
  function refresh() {
    const charges = [...form.querySelectorAll('[data-charge]')].filter(el => el.value);
    const valid = payable.value && payable.validity.valid;
    total.textContent = valid ? 'Rs. '+amount.format(payable.valueAsNumber) : 'Check amount';
    const gap = Math.round(payable.valueAsNumber*100) - charges.reduce((n,el)=>n+Math.round(el.valueAsNumber*100),0);
    status.textContent = !valid || !charges.length || charges.some(el => !el.validity.valid)
      ? 'Check against the printed bill' : gap === 0 ? 'Itemized charges match payable'
      : 'Charges are Rs. '+amount.format(Math.abs(gap)/100)+(gap < 0 ? ' above' : ' below')+' the payable';
  }
  form.addEventListener('input', e => {
    if (e.target.id !== 'confirm_review') form.elements.confirm_review.checked = false;
    refresh();
  });
  refresh();
})();

document.querySelector('a[href="#sources"]').onclick = () => {document.getElementById('sources').open = true;};

(() => {
  const output = document.getElementById('import-total');
  if (!output) return;
  const fields = ['peak','offpeak'].map(id=>document.getElementById(id));
  function updateImports() {
    output.textContent = fields.every(f => f && f.value && f.validity.valid)
      ? 'Grid imports: ' + Number((fields[0].valueAsNumber + fields[1].valueAsNumber).toFixed(3)) + ' kWh.' : '';
  }
  fields.forEach(field => field?.addEventListener('input', updateImports));
  updateImports();
})();
(() => {
  const form = document.querySelector('.review-form');
  const mode = form.elements.unit_mode;
  const units = document.getElementById('reported_units');
  const note = document.getElementById('meter-math');
  const restore = form.querySelector('.restore-units');
  const previous = form.elements.previous_reading;
  const current = form.elements.current_reading;
  const register = form.elements.solar_offpeak;
  function calculate() {
    const before = previous.valueAsNumber, after = current.valueAsNumber;
    const delta = Number((after - before).toFixed(6));
    const valid = Number.isFinite(delta) && before >= 0 && after >= before;
    const auto = mode.value === 'auto';
    if (auto) units.value = valid ? delta : '';
    if (restore) restore.hidden = auto;
    const conflict = valid && register?.value && Math.abs(register.valueAsNumber - delta) > .0005;
    const mismatch = valid && !register && units.value && Math.abs(units.valueAsNumber - delta) > .0005;
    note.classList.toggle('attention', Boolean(conflict || mismatch || after < before));
    note.textContent = !valid ? (after < before ? 'Reading decreased. Check dates or a meter reset.' : 'Enter both readings to compare.')
      : (auto ? 'Calculated' : 'Meter change') + ' · ' + after + ' − ' + before + ' = ' + delta + ' kWh'
        + (conflict ? ' · Check off-peak import' : mismatch ? ' · Check printed units and meter multiplier' : '');
  }
  form.addEventListener('input', event => {
    if (event.target === units) mode.value = 'manual';
    calculate();
  });
  restore?.addEventListener('click', () => {
    mode.value = 'auto';
    form.elements.confirm_review.checked = false;
    calculate();
  });
  calculate();
})();
