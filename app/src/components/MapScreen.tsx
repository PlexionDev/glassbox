"use client";
import { BundleGate } from "./BundleGate.tsx";
import { DistrictMap } from "./DistrictMap.tsx";

export function MapScreen() {
  return <BundleGate>{(b) => <DistrictMap bundle={b} />}</BundleGate>;
}
