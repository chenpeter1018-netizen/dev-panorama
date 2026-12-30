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
