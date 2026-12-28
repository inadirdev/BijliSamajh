(() => {
 const form=document.querySelector('#tariff-form');
 if(!form)return;
 const result=document.querySelector('#tariff-result');
 const fmt=n=>'Rs. '+Number(n).toLocaleString('en-PK',{minimumFractionDigits:2,maximumFractionDigits:2});
 const labels={energy:'Energy at tariff rate',fixed:'Fixed charge',fca:'Fuel adjustment',qta:'Quarterly adjustment',duty:'Electricity duty',gst_base:'GST taxable base',gst:'GST',other:'Other charges',export_credit:'Solar export credit'};
 const fields=['units','profile','billing_month','load_kw','peak_units','offpeak_units','mdi_kw','fca_per_unit','qta_per_unit','gst_rate','duty_rate','other_charges','gst_on_adjustments','prepaid','solar','export_units','export_rate'];
 const actual=Number(form.dataset.actual);let sequence=0;
 function update(){
  const d=Object.fromEntries(fields.map(k=>[k,(k==='solar'||k==='prepaid'||k==='gst_on_adjustments')?form.elements[k].checked:form.elements[k].value]));
  const tou=d.profile==='tou';
  form.elements.units.disabled=tou;form.elements.peak_units.disabled=!tou;form.elements.offpeak_units.disabled=!tou;
  form.elements.load_kw.disabled=d.profile==='lifeline';form.elements.mdi_kw.disabled=!tou;
  const noAdjustments=d.profile==='lifeline'||d.prepaid;
  form.elements.fca_per_unit.disabled=noAdjustments;form.elements.qta_per_unit.disabled=noAdjustments;
  const run=++sequence;
  fetch('/api/bill-estimate',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':document.querySelector('meta[name="csrf-token"]').content},body:JSON.stringify(d)})
  .then(r=>r.json().then(body=>({ok:r.ok,body}))).then(({ok,body})=>{
   if(run!==sequence)return;
   if(!ok)throw Error(body.error||'Could not calculate this scenario.');
   const lines=Object.entries(labels).map(([k,l])=>'<div><span>'+l+'</span><b>'+fmt(body[k])+'</b></div>').join('');
   const fixedBasis=body.fixed_basis_kw!==null&&body.fixed_basis_kw!==undefined?'<small>TOU fixed charge uses '+body.fixed_basis_kw+' kW (higher of MDI and 50% of sanctioned load).</small>':'';
   const comparison=Number.isFinite(actual)&&actual>0?'<p class="tariff-compare">Saved selected bill · '+fmt(actual)+' <span>Scenario difference · '+fmt(body.total-actual)+'</span></p>':'';
   result.innerHTML='<div class="tariff-total"><span>Estimated payable amount</span><strong>'+fmt(body.total)+'</strong><small>'+body.slab+' · '+Number(body.units).toLocaleString()+' kWh'+(body.export_credit?' · export credit '+fmt(body.export_credit):'')+'</small></div>'+comparison+'<div class="tariff-lines">'+lines+'</div>'+fixedBasis+'<small>Rate schedule · '+body.schedule+' · '+(body.billing_month==='other'?'other billing month':body.billing_month)+' adjustment inputs</small>';
  }).catch(e=>{if(run===sequence)result.textContent=e.message});
 }
 form.elements.billing_month.addEventListener('change',()=>{const current=form.elements.billing_month.value!=='other';form.elements.fca_per_unit.value=current?'2.86':'0';form.elements.qta_per_unit.value=current?'1.1948':'0';if(form.elements.profile.value==='lifeline'||form.elements.prepaid.checked){form.elements.fca_per_unit.value='0';form.elements.qta_per_unit.value='0'}update()});
 form.elements.profile.addEventListener('change',()=>{if(form.elements.profile.value==='lifeline'||form.elements.prepaid.checked){form.elements.fca_per_unit.value='0';form.elements.qta_per_unit.value='0'}else if(form.elements.billing_month.value!=='other'){form.elements.fca_per_unit.value='2.86';form.elements.qta_per_unit.value='1.1948'}update()});
 form.elements.prepaid.addEventListener('change',()=>{if(form.elements.prepaid.checked||form.elements.profile.value==='lifeline'){form.elements.fca_per_unit.value='0';form.elements.qta_per_unit.value='0'}else if(form.elements.billing_month.value!=='other'){form.elements.fca_per_unit.value='2.86';form.elements.qta_per_unit.value='1.1948'}update()});
 form.addEventListener('input',update);form.addEventListener('change',update);update();
})();