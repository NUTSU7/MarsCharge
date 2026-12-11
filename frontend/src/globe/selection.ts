export interface PointerHandlers {
  click(x: number, y: number): void;
  command(x: number, y: number): void;
  box(x0: number, y0: number, x1: number, y1: number): void;
}

const DRAG_PX = 5;

/** Left click selects, shift+drag draws a selection box, right click orders a move. */
export function attachSelection(host: HTMLElement, target: HTMLElement, handlers: PointerHandlers) {
  const box = document.createElement("div");
  box.className = "select-box";
  box.hidden = true;
  host.appendChild(box);
  let start: { x: number; y: number; button: number; shift: boolean } | null = null;

  const local = (e: PointerEvent) => {
    const r = target.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  };
  const down = (e: PointerEvent) => {
    start = { ...local(e), button: e.button, shift: e.shiftKey };
  };
  const move = (e: PointerEvent) => {
    if (!start || start.button !== 0 || !start.shift) return;
    const p = local(e);
    box.hidden = false;
    Object.assign(box.style, {
      left: `${Math.min(p.x, start.x)}px`,
      top: `${Math.min(p.y, start.y)}px`,
      width: `${Math.abs(p.x - start.x)}px`,
      height: `${Math.abs(p.y - start.y)}px`,
    });
  };
  const up = (e: PointerEvent) => {
    if (!start) return;
    const s = start;
    start = null;
    box.hidden = true;
    const p = local(e);
    const dragged = Math.hypot(p.x - s.x, p.y - s.y) > DRAG_PX;
    // ctrl+click is the right click of one-button Mac setups.
    if (s.button === 2 || (s.button === 0 && e.ctrlKey)) {
      if (!dragged) handlers.command(p.x, p.y);
    } else if (s.button === 0 && dragged && s.shift) {
      handlers.box(Math.min(s.x, p.x), Math.min(s.y, p.y), Math.max(s.x, p.x), Math.max(s.y, p.y));
    } else if (s.button === 0 && !dragged) {
      handlers.click(p.x, p.y);
    }
  };
  const menu = (e: Event) => e.preventDefault();

  target.addEventListener("pointerdown", down);
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", up);
  target.addEventListener("contextmenu", menu);
  return () => {
    target.removeEventListener("pointerdown", down);
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", up);
    target.removeEventListener("contextmenu", menu);
    box.remove();
  };
}
