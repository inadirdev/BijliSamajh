(() => {
  const form = document.querySelector('#appliance');
  if (!form) return;
  const cycle = JSON.parse(document.querySelector('#cycle-data')?.textContent || 'null');
  const output = document.querySelector('#device-result');
  const f = form.elements;
  const fmt = n => n.toLocaleString('en-US', {maximumFractionDigits: 3});
  function update() {
    const hours = f.hours.valueAsNumber, planned = f.planned.valueAsNumber;
    if (!form.checkValidity() || planned > hours) {
      output.textContent = 'Check the input limits. New hours must be at or below current hours.';
      return;
    }
    const days = cycle?.remaining || 30;
    const factor = f.watts.valueAsNumber * f.qty.valueAsNumber * days / 1000;
    const saved = factor * (hours - planned);
    const projected = cycle?.total - saved;
    const lines = [fmt(hours*factor)+' → '+fmt(planned*factor)+' kWh over '+days+' days',
      fmt(saved)+' kWh saved · '+fmt(saved/days)+' kWh/day'];
    if (!cycle?.remaining || cycle.grid) {
      lines.push('Appliance energy only. A standard open cycle is needed to estimate bill impact.');
    } else if (hours*factor > cycle.total-cycle.used) {
      lines.push('This setup exceeds forecast remaining usage. Check watts and runtime before estimating savings.');
    } else {
      lines.push('Revised cycle estimate · '+fmt(projected)+' kWh');
      if (cycle.target != null) lines.push(fmt(Math.abs(projected-cycle.target))+' kWh '+(projected>cycle.target?'above':'within')+' target');
      if (cycle.rate != null) lines.push('Approx. Rs. '+fmt(saved*cycle.rate)+' at Rs. '+fmt(cycle.rate)+'/kWh historical average. Actual savings depend on slabs and fixed charges.');
    }
    output.textContent = lines.join('\n');
  }
  form.oninput = e => {
    if (e.target === f.watts) f.preset.value = '';
    if (e.target === f.preset && f.preset.value) f.watts.value = f.preset.value;
    update();
  };
  form.onreset = () => requestAnimationFrame(update);
  update();
})();
