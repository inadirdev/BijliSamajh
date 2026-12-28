(() => {
  const id = key => document.getElementById(key);
  const all = selector => [...document.querySelectorAll(selector)];
  const launcher = id('assistantLauncher');
  const actions = document.querySelector('.authenticated-actions');
  if (actions && launcher && !document.querySelector('.energy, #dostForm')) {
    actions.prepend(launcher);
  }
  const marks = id('marks');
  marks?.addEventListener('click', () => {
    const enabled = marks.getAttribute('aria-pressed') !== 'true';
    marks.setAttribute('aria-pressed', enabled);
    document.querySelector('.proof-page').classList.toggle('marks-off', !enabled);
  });
  if (id('field-count')) {
    const fields = all('.review-input-card input:not([type=hidden])');
    const refresh = () => {
      const filled = fields.filter(x=>x.value!=='').length;
      id('field-count').textContent = filled+' / '+fields.length+' filled';
    };
    document.querySelector('.review-form').addEventListener('input',refresh);
    refresh();
  }
  const share = id('charge-share');
  if (share) {
    const amounts = all('.statement-line strong').map(node=>({
      node, original:node.textContent, value:Number(node.textContent.replace('Rs. ','').replaceAll(',',''))
    }));
    const total = amounts.reduce((n,a)=>n+Math.max(a.value,0),0);
    share.hidden = !total;
    share.onclick = () => {
      const show = share.getAttribute('aria-pressed') !== 'true';
      share.setAttribute('aria-pressed',show);
      share.textContent = show?'Show rupees':'Show % of positive charges';
      for (const a of amounts) {
        a.node.textContent = show && a.value>=0 ? (100*a.value/total).toFixed(1)+'%' : a.original;
      }
    };
  }
  const order = id('sort-records');
  if (order) {
    const rows = all('[data-record]');
    const score = row => {
      if(order.value==='default') return -rows.indexOf(row);
      if(order.value==='month') return Number(row.dataset.month.slice(0,7).replace('-',''));
      const n = Number(row.cells[order.value==='amount'?4:2].textContent.replaceAll(',',''));
      return Number.isFinite(n)?n:-Infinity;
    };
    order.onchange = () => {
      if(rows.length) rows[0].parentElement.append(...[...rows].sort((a,b)=>score(b)-score(a)));
    };
  }
  const preview = id('reading-preview');
  if (preview) {
    const meter = id('cumulative_reading'), date = id('timestamp');
    const readings = all('[data-reading]').map(r=>r.dataset).sort((a,b)=>a.date.localeCompare(b.date));
    function update(){
      const day = date.value, value = meter.valueAsNumber;
      preview.textContent = '';
      if (!day || !meter.validity.valid) return;
      const before = readings.filter(r=>r.date<day).at(-1);
      const after = readings.find(r=>r.date>=day);
      const issue = after?.date===day?'A reading already exists on this date.':
        value<Number(before?.reading)||value>Number(after?.reading)?'Reading conflicts with a nearby date. Check the meter and date.':'';
      preview.classList.toggle('reading-warning',Boolean(issue));
      if(issue || !before){
        preview.textContent = issue || 'This will be your opening meter reading.';
        return;
      }
      const days = (Date.parse(day)-Date.parse(before.date))/86400000;
      const units = value-Number(before.reading);
      preview.textContent = units.toLocaleString('en-PK')+' kWh since '+before.date+' · '+(units/days).toFixed(2)+' kWh/day over '+days+' days';
    }
    meter.form.addEventListener('input',update);
    update();
  }
  const form = id('dostForm');
  if (form) {
    const field = id('question');
    const prompts = document.querySelector('.question-chips');
    const options = {
      en:['Explain my bill','How can I save electricity?','Explain my meter readings'],
      roman:['Mera bill samjhao','Bijli kaise bachaun?','Meri meter reading samjhao'],
      ur:['میرا بل سمجھائیں','بجلی کیسے بچاؤں؟','میٹر کی ریڈنگ سمجھائیں']
    };
    options.auto = [...prompts.children].map(b=>b.textContent);
    const translate = () => prompts.replaceChildren(...options[id('dostLang').value].map(label=>{
      const btn=document.createElement('button');
      btn.type='button'; btn.dir='auto'; btn.textContent=label;
      return btn;
    }));
    id('dostLang').onchange=translate;
    translate();
    const count=()=>id('question-count').textContent=field.value.length+' / '+field.maxLength;
    field.addEventListener('input',count);

    count();
    id('reset-question').onclick=()=>{field.value='';count();field.focus();};
    form.onsubmit=()=>{
      const submit=form.querySelector('[type=submit]');
      submit.disabled=true;
      submit.textContent='Preparing answer…';
    };
    const answer = document.querySelector('.dost-result');
    if(answer){
      id('dostBill').onchange=()=>answer.hidden=true;
      id('copy-answer').onclick=async event=>{
        const button=event.currentTarget;
        try {
          await navigator.clipboard.writeText(answer.querySelector('p').textContent);
          button.textContent='Copied';
        } catch {button.textContent='Select the answer to copy';}
      };
    }
  }
})();
