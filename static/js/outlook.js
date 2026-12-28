(() => {
  const el = id => document.getElementById(id);
  const data = JSON.parse(el('cycle-data').textContent);
  const fmt = n => n.toLocaleString('en-PK',{maximumFractionDigits:1});
  const line = (label, color, points, dash=[]) => ({
    label, data:points, borderColor:color, backgroundColor:color,
    borderWidth:2.5, borderDash:dash, pointRadius:4,pointHoverRadius:7, tension:0
  });
  const start = {x:data.elapsed,y:data.used};
  const end = y => ({x:30,y});
  const whatIf = line('Scenario','#078578',[start,end(data.total)],[3,4]);
  const series = [
    line('Forecast','#4754dc',[start,end(data.total)],[8,4]),whatIf
  ];
  if (data.actual.length) series.unshift(line('Meter','#10294e',data.actual.map(([x,y])=>({x,y}))));
  if (data.target != null) series.push(line('Target','#af6400',[{x:0,y:data.target},end(data.target)],[6,4]));
  if (data.prior != null && (data.elapsed || Math.abs(data.prior*30-data.total) > 0.01)) series.push(line('Prior pace','#879ab3',[{x:0,y:0},end(data.prior*30)]));
  let chart;
  function update(){
    const pct = Number(el('cut').value);
    const saved = (data.total-data.used)*pct/100;
    document.querySelectorAll('[data-cut]').forEach(btn => btn.setAttribute('aria-pressed', Number(btn.dataset.cut) === pct));
    el('cut-pct').textContent = pct+'%';
    el('scenario').textContent = fmt(data.total-saved)+' kWh projected · '+fmt(saved)+' kWh less'+
      (data.rate == null ? '' : ' · about Rs. '+fmt(saved*data.rate)+' lower at the same effective cost');
    whatIf.data[1] = end(data.total-saved);
    chart?.update('none');
  }
  document.querySelectorAll('[data-cut]').forEach(btn => btn.onclick = () => {
    el('cut').value = btn.dataset.cut;
    update();
  });
  el('cut').oninput = update;
  update();
  chart = new Chart(el('cycle-trend'),{type:'line',data:{datasets:series},
    options:{maintainAspectRatio:false,interaction:{intersect:false,mode:'nearest'},
      scales:{x:{type:'linear',min:0,max:30,ticks:{stepSize:5,callback:x=>'Day '+x}},y:{beginAtZero:true,title:{display:true,text:'kWh'}}},
      plugins:{legend:{position:'bottom',labels:{boxWidth:15}},tooltip:{callbacks:{title:items=>'Day '+items[0].parsed.x,label:i=>i.dataset.label+' · '+fmt(i.parsed.y)+' kWh'}}}}});
})();