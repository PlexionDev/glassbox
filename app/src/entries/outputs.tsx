import { createRoot } from "react-dom/client";
import { OutputsPage } from "../components/outputs/OutputsPage.tsx";
import "../theme/outputs-doc.css";
import "../theme/outputs-page.css";

createRoot(document.getElementById("root")!).render(<OutputsPage />);
