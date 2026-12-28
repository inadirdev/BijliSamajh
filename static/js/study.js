(() => {
  const get = id => document.getElementById(id);
  const data = JSON.parse(get('study-data').textContent);
  function update() {
    const split = data[get('study-split').value];
    const city = get('study-city').value;
    const group = city ? split.cities[city] : split;
    const body = get('study-results');
    body.replaceChildren();
    const count = group.rows ?? split.test;
    get('study-note').textContent = count.toLocaleString() + ' predictions across ' + group.homes +
      ' household(s) · ' + split.train.toLocaleString() + ' training rows across ' + split.train_homes + ' homes';
    const metric = get('study-metric').value;
    const rank = rows => [...rows].sort((a,b)=>a[metric]-b[metric]);
    const ranked = rank(group.scores);
    const best = ranked[0];
    const base = ranked.find(r=>r.model==='Persistence')[metric];
    const gain = base ? 100*(1-best[metric]/base) : null;
    get('lab-best').textContent = best.model;
    get('lab-value').textContent = best[metric].toFixed(4)+' kW';
    get('lab-insight').textContent = (gain === null || best.model==='Persistence' ? '' : gain.toFixed(1)+'% less error than repeating the last hour. ') +
      'Lead over '+ranked[1].model+' is '+(ranked[1][metric]-best[metric]).toFixed(5)+' kW.';
    const node = (tag, label) => {
      const el = document.createElement(tag);
      el.textContent = label;
      return el;
    };
    get('lab-bars').replaceChildren(...ranked.map(score=>{
      const row = node('div','');
      const track = node('span','');
      const bar = node('i','');
      bar.style.width = 100*score[metric]/(ranked.at(-1)[metric] || 1)+'%';
      track.append(bar);
      row.append(node('span',score.model),track,node('b',score[metric].toFixed(4)));
      return row;
    }));
    const cityMax = Math.max(...Object.values(split.cities).map(run=>rank(run.scores)[0][metric]), 1e-6);
    get('lab-cities').replaceChildren(...Object.entries(split.cities).map(([place,run])=>{
      const button = node('button',place);
      button.type = 'button';
      button.setAttribute('aria-pressed',String(city===place));
      const winner = rank(run.scores)[0];
      button.append(node('b',winner.model+' · '+winner[metric].toFixed(3)));
      button.style.backgroundImage = 'linear-gradient(#69d5c9,#69d5c9)';
      button.style.backgroundSize = (100*winner[metric]/cityMax)+'% 2px';
      button.style.backgroundRepeat = 'no-repeat';
      button.style.backgroundPosition = 'left bottom';
      button.onclick = () => {get('study-city').value = city===place ? '' : place; update();};
      return button;
    }));
    const max = Math.max(...group.scores.map(x => x.mae), .000001);
    group.scores.forEach((score,i) => {
      const row = body.insertRow();
      const name = document.createElement('th');
      name.scope = 'row';
      name.textContent = score.model;
      row.append(name);
      for (const field of ['mae','rmse','r2','macro_mae']) {
        const cell = row.insertCell();
        cell.textContent = score[field].toFixed(4);
        if (field === 'mae') {
          const bar = document.createElement('div');
          bar.style.cssText = 'height:5px;border-radius:6px;margin-top:5px;width:' +
            (100*score.mae/max) + '%;background:' + (i ? '#8bb9ee' : '#008677');
          cell.append(bar);
        }
      }
    });
  }
  get('study-metric').onchange = get('study-city').onchange = get('study-split').onchange = update;
  update();
})();