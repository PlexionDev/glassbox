"use client";
import { BundleGate } from "./BundleGate.tsx";
import { ChamberView } from "./ChamberView.tsx";

export function ChamberScreen() {
  return <BundleGate>{(b) => <ChamberView bundle={b} />}</BundleGate>;
}
