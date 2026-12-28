(() => {
  const filter = document.querySelector('.record-filter');
  if (filter) {
    const rows = [...filter.parentElement.querySelectorAll('[data-record]')];
    const input = filter.querySelector('input');
    const count = filter.querySelector('output');
    function update() {
      const query = input.value.trim().toLowerCase().replaceAll(',','');
      let visible = 0;
      for (const row of rows) {
        row.hidden = !row.textContent.toLowerCase().replaceAll(',','').includes(query);
        if (!row.hidden) visible++;
      }
      count.textContent = visible ? visible+' of '+rows.length+' shown' : 'No matches. Try another search.';
    }
    input.addEventListener('input',update);
    filter.hidden = false;
    update();
  }
  const prompts = document.querySelector('.question-chips');
  if (prompts) {
    prompts.hidden = false;
    prompts.addEventListener('click',event=>{
      const button = event.target.closest('button');
      if (!button) return;
      const field = document.getElementById('question');
      field.value = button.textContent;
      field.dispatchEvent(new Event('input'));
      field.focus();
    });
  }
})();
