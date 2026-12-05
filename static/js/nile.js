/* Bottle order builder, filter drawer, dashboard menu, banner preview. Events are delegated,
   so they keep working after the animated page changes. */
(() => {
  const money = n => 'Rs ' + Math.round(n).toLocaleString('en-US');

  function total(form) {
    let bottles = 0, litres = 0, cost = 0, saved = 0;
    form.querySelectorAll('.builder-row').forEach(row => {
      const d = row.dataset, input = row.querySelector('input');
      const q = Math.max(0, parseInt(input.value, 10) || 0), units = q * Number(d.size);
      bottles += units; litres += units * Number(d.litres); cost += q * Number(d.price); saved += q * Number(d.saving);
      row.classList.toggle('picked', q > 0);
    });
    const set = (k, v) => { form.querySelector(`[data-sum="${k}"]`).textContent = v; };
    set('bottles', bottles); set('litres', Math.round(litres * 100) / 100); set('total', money(cost));
    set('saved', saved ? 'Bundle saving: ' + money(saved) : 'Delivery fee is added in the cart.');
  }

  document.addEventListener('click', e => {
    const step = e.target.closest('.stepper button');
    if (step) {
      const input = step.closest('.builder-row').querySelector('input');
      if (input.disabled) return;
      const min = Number(input.dataset.min), max = Number(input.max);
      let q = parseInt(input.value, 10) || 0;
      const d = Number(step.dataset.step);
      q = d > 0 ? (q < min ? min : q + 1) : (q <= min ? 0 : q - 1);
      input.value = Math.max(0, Math.min(max, q));
      total(input.form);
    }
    const filters = e.target.closest('.filter-toggle');
    if (filters) filters.setAttribute('aria-expanded', filters.closest('.filterbox').classList.toggle('open'));
    const side = e.target.closest('.side-toggle');
    if (side) side.setAttribute('aria-expanded', side.closest('.side').classList.toggle('open'));
  });
  document.addEventListener('input', e => { if (e.target.closest('.builder-row')) total(e.target.form); });
  document.addEventListener('change', e => {
    const preview = document.querySelector(`[data-preview-for="${e.target.id}"]`);
    if (preview && e.target.files?.[0]) { preview.src = URL.createObjectURL(e.target.files[0]); preview.hidden = false; }
  });
})();
