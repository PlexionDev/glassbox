import Link from "next/link";

export default function Home() {
  return (
    <>
      <h1>Glassbox Housing</h1>
      <p>
        Estimates of the homes a state housing bill is likely to allow, for each legislative district, as a median and an 80% range, relative to current law.
      </p>
      <div className="grid2">
        <Link className="card tile" href="/chamber/">
          <h2>Chamber view</h2>
          <p>House and Senate districts side by side, with the House and Senate ADU bills (HB 2186 and SB 1346) next to each other.</p>
        </Link>
        <Link className="card tile" href="/map/">
          <h2>District map</h2>
          <p>Districts shaded by a measure you choose: the median, either end of the range, or how wide the range is.</p>
        </Link>
      </div>
      <p className="note">This build reads a labelled fixture bundle of synthetic numbers. It does not read any model run.</p>
    </>
  );
}
