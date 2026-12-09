/* Keep keyboard navigation within the open table; restore the dashboard on close. */
(() => {
  let active = null, previousFocus = null, background = [];
  let filterTimer = null;
  const filterInput = '.sidenav-layout #line-table th.dash-filter input[type="text"]';
  function cancelPendingFilter() {
    clearTimeout(filterTimer);
    filterTimer = null;
  }
  function scheduleFilter(event) {
    const input = event.target;
    if (!input.matches?.(filterInput) || event.isComposing) return;
    cancelPendingFilter();
    filterTimer = setTimeout(() => {
      filterTimer = null;
      if (!input.isConnected || !active?.contains(input)) return;
      // DataTable commits its controlled editor through this public keyboard action.
      // Keep focus and the caret in the field while its results are refreshed.
      input.dispatchEvent(new KeyboardEvent('keydown', {
        key:'Enter', code:'Enter', keyCode:13, which:13, bubbles:true,
      }));
    }, 250);
  }
  const focusable = 'button:not([disabled]),a[href],input:not([disabled]),select:not([disabled]),summary,[tabindex]:not([tabindex="-1"])';
  const visible = element => !element.closest('[hidden],[inert]') && element.getClientRects().length > 0;
  function sync() {
    document.querySelectorAll('.sidenav-layout #line-table th.dash-filter input[type="text"]').forEach(input => {
      const column = input.closest('th').getAttribute('data-dash-column');
      const headers = document.querySelectorAll(`#line-table th[data-dash-column="${column}"] .column-header-name`);
      const label = headers[headers.length - 1]?.textContent || column;
      input.setAttribute('aria-label', `Filtrar ${label}`);
      input.title = 'Filtra enquanto você digita, sem distinguir maiúsculas, minúsculas ou acentos. Use = para igual, != para diferente, > ou < para comparar valores.';
    });
    const drawer = document.getElementById('table-drawer');
    const next = drawer && !drawer.hidden ? drawer : null;
    if (next === active) return;
    if (active) {
      cancelPendingFilter();
      background.forEach(([element, inert]) => { element.inert = inert; });
      background = [];
      if (!next && previousFocus?.isConnected) previousFocus.focus({preventScroll:true});
    }
    active = next;
    if (!active) return;
    previousFocus = document.activeElement;
    background = Array.from(active.parentElement.children)
      .filter(element => element !== active && !element.classList.contains('table-backdrop'))
      .map(element => [element, element.inert]);
    background.forEach(([element]) => { element.inert = true; });
    active.querySelector('#table-close')?.focus({preventScroll:true});
  }
  document.addEventListener('keydown', event => {
    if (!active) return;
    if (event.key === 'Escape') {
      event.preventDefault(); active.querySelector('#table-close')?.click(); return;
    }
    if (event.key !== 'Tab') return;
    const elements = Array.from(active.querySelectorAll(focusable)).filter(visible);
    const first = elements[0], last = elements[elements.length - 1];
    if (event.shiftKey && (document.activeElement === first || !active.contains(document.activeElement))) {
      event.preventDefault(); last?.focus();
    } else if (!event.shiftKey && (document.activeElement === last || !active.contains(document.activeElement))) {
      event.preventDefault(); first?.focus();
    }
  });
  document.addEventListener('click', event => {
    if (event.target.closest?.('#table-clear-filters')) cancelPendingFilter();
    if (active && event.target.classList.contains('table-backdrop')) active.querySelector('#table-close')?.click();
  });
  document.addEventListener('input', scheduleFilter);
  document.addEventListener('compositionend', scheduleFilter);
  new MutationObserver(sync).observe(document.documentElement, {subtree:true,childList:true,attributes:true,attributeFilter:['hidden']});
  sync();
})();
