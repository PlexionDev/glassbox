import { useEffect, useRef, type ReactNode } from "react";

/** The sections stay mounted so closing a section preserves controls, drafts and figure citations. */
export function Chapter({ title, detail, active, children }: {
  title: string; detail: string; active?: boolean; children: ReactNode;
}) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => { if (active && ref.current) ref.current.open = true; }, [active]);
  return (
    <details ref={ref} className="ws-chapter">
      <summary><strong>{title}</strong><span>{detail}</span></summary>
      {children}
    </details>
  );
}

const chapters = () => Array.from(document.querySelectorAll<HTMLDetailsElement>(".ws .ws-chapter"));
function setOpen(open: boolean) { for (const d of chapters()) d.open = open; }
function reveal(hash: string) {
  if (!/^#(?:ws|src)-[\w-]+$/.test(hash)) return null;
  const target = document.getElementById(hash.slice(1));
  const chapter = target?.closest<HTMLDetailsElement>("details.ws-chapter");
  if (chapter) chapter.open = true;
  return target;
}

/** Keep stable citation links, skip links, same-hash jumps and printing independent of disclosure state. */
export function ChapterControls({ allSources }: { allSources: boolean }) {
  useEffect(() => { if (allSources) setOpen(true); }, [allSources]);
  useEffect(() => {
    function onClick(e: MouseEvent) {
      if (e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
      const a = e.target instanceof Element && e.target.closest<HTMLAnchorElement>('a[href^="#"]');
      if (a) reveal(a.hash);
    }
    function jump() { reveal(window.location.hash)?.scrollIntoView({ block: "start" }); }
    let restore: HTMLDetailsElement[] = [];
    function before() {
      restore.push(...chapters().filter(d => !d.open));
      setOpen(true);
    }
    function after() { for (const d of restore) d.open = false; restore = []; }
    document.addEventListener("click", onClick);
    window.addEventListener("hashchange", jump);
    window.addEventListener("beforeprint", before);
    window.addEventListener("afterprint", after);
    const frame = requestAnimationFrame(jump);
    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener("click", onClick);
      window.removeEventListener("hashchange", jump);
      window.removeEventListener("beforeprint", before);
      window.removeEventListener("afterprint", after);
    };
  }, []);
  return (
    <div className="ws-chapter-tools">
      <h2 className="ws-h2">Explore this result</h2>
      <button className="ws-linkish" type="button" onClick={() => setOpen(true)}>Expand all</button>
      <button className="ws-linkish" type="button" onClick={() => setOpen(false)}>Collapse all</button>
    </div>
  );
}
