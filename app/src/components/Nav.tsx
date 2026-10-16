import Link from "next/link";

export function Nav() {
  return (
    <header className="nav">
      <Link href="/" className="brand">Glassbox Housing</Link>
      <nav aria-label="Main">
        <Link href="/chamber/">Chamber view</Link>
        <Link href="/map/">District map</Link>
      </nav>
    </header>
  );
}
