/** Keep the map and the page in place. Only move the list if the row is clipped. */
export function revealRank(list: HTMLDivElement, row: HTMLTableRowElement) {
  const height = list.clientHeight;
  if (!height) return; // A collapsed chapter will be measured again when opened.
  const top = list.getBoundingClientRect().top + list.clientTop;
  const header = list.querySelector("thead")?.getBoundingClientRect().height ?? 0;
  const box = row.getBoundingClientRect();
  if (box.top >= top + header && box.bottom <= top + height) return;
  const center = (height + header) / 2;
  list.scrollTop += box.top - top + box.height / 2 - center;
}
