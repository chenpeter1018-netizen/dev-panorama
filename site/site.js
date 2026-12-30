// A checkpoint and its report always move together. No network or project access.
for (const group of document.querySelectorAll('[role="group"]')) {
  const buttons = [...group.querySelectorAll('button[aria-controls]')];
  function show(target) {
    for (const button of buttons) {
      const selected = button === target;
      button.setAttribute('aria-pressed', String(selected));
      document.getElementById(button.getAttribute('aria-controls')).hidden = !selected;
    }
  }
  buttons.forEach((button, index) => {
    button.addEventListener('click', () => show(button));
    button.addEventListener('keydown', event => {
      const offset = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[event.key];
      if (!offset) return;
      event.preventDefault();
      const next = buttons[(index + offset + buttons.length) % buttons.length];
      next.focus();
      show(next);
    });
  });
}

// The displayed value is the same digest shipped in the release checksum file.
for (const btn of document.querySelectorAll('[data-copy]')) {
  const label = btn.textContent;
  btn.setAttribute('aria-live', 'polite');
  let timer;
  btn.addEventListener('click', async () => {
    const code = btn.previousElementSibling;
    try {
      await navigator.clipboard.writeText(code.textContent.trim());
      btn.textContent = btn.dataset.done;
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      btn.textContent = btn.dataset.fail;
    }
    clearTimeout(timer);
    timer = setTimeout(() => {btn.textContent = label;}, 3200);
  });
}
