import { createRoot } from "react-dom/client";
import { HeroPrototype } from "../components/hero/HeroPrototype.tsx";
import "../theme/hero.css";

createRoot(document.getElementById("root")!).render(<HeroPrototype />);
