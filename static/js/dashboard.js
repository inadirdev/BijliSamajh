(() => {
  const get = id => document.getElementById(id);
  const {rows, lines} = JSON.parse(get('power-data').textContent);
  const metric = get('measure');
  metric.value = ['units','imports','amount'].find(key => rows.at(-1)?.[key] != null) || 'units';
  let trend;
  function render() {
    const key = metric.value;
    const series = rows.filter(row => row[key] != null).slice(-Number(get('range').value));
    const values = series.map(r=>r[key]);
    const fmt = n => n.toLocaleString('en-PK',{maximumFractionDigits:2});
    const average = values.reduce((sum,v)=>sum+v,0)/values.length;
    const line = get('plot-type').value === 'line';
    get('series-note').textContent = values.length > 1 ?
      'Average '+fmt(average)+'   ·   Highest '+fmt(Math.max(...values))+'   ·   '+values.length+' periods'
      : values.length ? 'One recorded period. Add a second bill to compare.' : '';
    get('trend-rows').replaceChildren(...series.map(r=>{
      const item = document.createElement('div');
      item.className = 'cost-row';
      const value = document.createElement('b');
      value.textContent = fmt(r[key]);
      item.append(r.label,value);
      return item;
    }));
    get('trend-rows').parentElement.hidden = !values.length;
    trend?.destroy();
    get('no-series').hidden = !!series.length;
    get('usage-chart').hidden = !series.length;
    if (!series.length) return;
    trend = new Chart(get('usage-chart'), {
      type:line?'line':'bar',
      data:{labels:series.map(row => row.label),datasets:[{
        label:metric.selectedOptions[0].text, data:series.map(row => row[key]),
        backgroundColor:line?'#0a99851a':values.map((_,i)=>i===values.length-1?'#087968':'#8dd7c7'),
        hoverBackgroundColor:'#245bce',borderColor:'#087968',pointBackgroundColor:'#087968',
        pointRadius:4,pointHoverRadius:6,fill:line,tension:0,
        borderRadius:7,maxBarThickness:54
      }]},
      options:{maintainAspectRatio:false,interaction:{intersect:false,mode:'index'},
        animation:matchMedia('(prefers-reduced-motion: reduce)').matches?false:{duration:300},
        plugins:{legend:{display:false},tooltip:{padding:13,backgroundColor:'#14283e'}},

        scales:{y:{beginAtZero:true,grid:{color:'#edf2f8'}},x:{grid:{display:false}}}}
    });
  }
  get('plot-type').onchange = metric.onchange = get('range').onchange = render;
  render();
  if (!lines.length) return;
  const colors = ['#196ad3','#0d998e','#f5b439','#795cce','#ce547c','#679a41','#568da5','#e37a48','#37508c','#995594','#45786b'];
  document.querySelectorAll('.cost-row i').forEach((dot,i)=>dot.style.backgroundColor=lines[i].amount>0?colors[i]:'#a1abb9');
  if (!lines.some(line=>line.amount>0)) {
    get('cost-ring').parentElement.hidden=true;
    return;
  }
  const sum = lines.reduce((n,l)=>n+Math.max(0,l.amount),0);
  const ring = new Chart(get('cost-ring'),{type:'doughnut',
    data:{labels:lines.map(line=>line.label),datasets:[{data:lines.map(line=>Math.max(0,line.amount)),backgroundColor:colors}]},
    options:{maintainAspectRatio:false,cutout:'72%',plugins:{legend:{display:false},tooltip:{callbacks:{
      label:ctx=>' Rs. '+ctx.raw.toLocaleString('en-PK')+' · '+(100*ctx.raw/sum).toFixed(1)+'%'
    }}}}
  });
  document.querySelectorAll('.cost-row i').forEach((dot,index)=>{
    if (!(lines[index].amount>0)) return;
    const row=dot.parentElement;
    row.tabIndex=0;
    row.title=(100*lines[index].amount/sum).toFixed(1)+'% of positive charges';
    function highlight(on) {
      ring.setActiveElements(on?[{datasetIndex:0,index}]:[]);
      ring.update('none');
    }
    for(const event of ['mouseenter','focus','mouseleave','blur'])
      row.addEventListener(event,()=>highlight(event==='mouseenter'||event==='focus'));
    row.append(' · '+(100*lines[index].amount/sum).toFixed(1)+'%');
  });
})();
(() => {
  const metric = document.getElementById('annual-metric');
  if (!metric || !window.Chart) return;
  const rows = JSON.parse(document.getElementById('annual-data').textContent);
  const labels = rows.map(([stamp]) => new Date(stamp+'-01T12:00:00')
    .toLocaleDateString('en-GB',{month:'short',year:'2-digit'}));
  const picker = document.getElementById('point-month');
  labels.forEach((label,i)=>picker.add(new Option(label,i)));
  picker.selectedIndex = rows.length-1;
  let style = 'bar';
  function series() {
    const values = rows.map(row => row[Number(metric.value)]);
    return {label:metric.selectedOptions[0].text, data:values,
      borderColor:'#4853d6',fill:style==='line',pointRadius:4,pointHoverRadius:7,
      backgroundColor:style==='line'?'#5868ed18':values.map((v,i)=>
        v<0?'#d78929':i===picker.selectedIndex?'#303bb5':'#7986ef'),
      pointBackgroundColor:values.map((v,i)=>i===picker.selectedIndex?'#17236c':'#6776f1'),
      borderRadius:6, maxBarThickness:36};
  }
  const chart = new Chart(document.getElementById('annual-chart'),{
    type:'bar',data:{labels,datasets:[series()]},
    options:{maintainAspectRatio:false,animation:false,
      interaction:{mode:'index',intersect:false},
      onClick:(_,items)=>{if(items.length){picker.selectedIndex=items[0].index;refresh();}},
      plugins:{legend:{display:false},tooltip:{displayColors:false,padding:12}},
      scales:{x:{grid:{display:false},ticks:{maxRotation:0,autoSkip:true}},
        y:{beginAtZero:true,grid:{color:c=>c.tick.value===0?'#9aaebd':'#edf2f5'}}}}
  });
  function refresh(){
    const value=rows[picker.selectedIndex][metric.value];
    const formatted=value?.toLocaleString('en-PK');
    document.getElementById('point-value').textContent=value==null?'Unavailable':
      metric.value==='1'?formatted+' kWh':'Rs. '+formatted;
    chart.config.type=style;
    chart.data.datasets=[series()];
    chart.update();
  }
  const buttons=document.querySelectorAll('.annual [data-style]');
  buttons.forEach(btn=>btn.onclick=()=>{
    style=btn.dataset.style;
    buttons.forEach(b=>b.setAttribute('aria-pressed',b===btn));
    refresh();
  });
  picker.onchange=metric.onchange=refresh;
  refresh();
})();
