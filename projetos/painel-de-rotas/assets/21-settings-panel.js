/* Dismiss the active floating panel without passing the click through to the map. */
(() => {
  let dismissClick = false;
  const opened = () => document.querySelector('.map-scene #filter-panel:not([hidden])') ||
    document.querySelector('.map-scene .scene-settings[open]');
  const close = (panel, restoreFocus = false) => {
    if (panel.id === 'filter-panel') {
      // Let Dash own hidden/aria-expanded and keep all applied filters intact.
      panel.querySelector('#filter-close')?.click();
      if (restoreFocus) {
        const observer = new MutationObserver(() => {
          if (!panel.hidden) return;
          observer.disconnect();
          document.getElementById('filter-toggle')?.focus({preventScroll:true});
        });
        observer.observe(panel, {attributes:true, attributeFilter:['hidden']});
      }
    } else {
      panel.open = false;
      if (restoreFocus) panel.querySelector('summary')?.focus({preventScroll:true});
    }
  };
  document.addEventListener('pointerdown', event => {
    dismissClick = false;
    const panel = opened();
    if (!panel || panel.contains(event.target)) return;
    close(panel, true);
    dismissClick = true;
    event.preventDefault();
    event.stopImmediatePropagation();
  }, true);
  document.addEventListener('click', event => {
    if(event.target.closest?.('.map-settings-close')) {
      const settings=event.target.closest('.scene-settings');
      if(settings)close(settings,true);
      event.preventDefault();
      return;
    }
    if (dismissClick) {
      dismissClick = false;
      event.preventDefault();
      event.stopImmediatePropagation();
      return;
    }
    const panel = opened();
    if (panel && !panel.contains(event.target)) close(panel);
  }, true);
  document.addEventListener('keydown', event => {
    const panel = opened();
    if (event.key !== 'Escape' || !panel) return;
    // Escape first dismisses an open filter dropdown; a second press closes the panel.
    if (panel.id === 'filter-panel' && panel.querySelector('.Select.is-open,[aria-expanded="true"][role="combobox"]')) return;
    close(panel, true);
    event.preventDefault();
    event.stopImmediatePropagation();
  }, true);
  document.addEventListener('focusin', event => {
    const panel = opened();
    if (panel && !panel.contains(event.target)) close(panel);
  });
})();
