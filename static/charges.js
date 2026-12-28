(() => {
  const inputs = [...document.querySelectorAll('[data-charge]')];
  const payable = document.getElementById('payable_amount');
  const amount = new Intl.NumberFormat('en-PK', {minimumFractionDigits:2, maximumFractionDigits:2});
  const money = cents => 'Rs. ' + amount.format(cents / 100);
  const cents = field => Math.round(field.valueAsNumber * 100);
  function update() {
    const entries = inputs.filter(field => field.value);
    const valid = entries.length && inputs.every(field => field.validity.valid);
    const total = entries.reduce((sum, field) => sum + cents(field), 0);
    document.getElementById('charge-total').textContent = valid ? money(total) : 'No valid subtotal';
    document.getElementById('charge-gap').textContent = valid && payable.value && payable.validity.valid
      ? money(cents(payable) - total) : 'Pending';
  }
  [...inputs, payable].forEach(field => field.addEventListener('input', update));
  update();
})();
