import { createRoot } from "react-dom/client";
import { Workspace } from "../components/workspace/Workspace.tsx";
import "../theme/workspace.css";

createRoot(document.getElementById("root")!).render(<Workspace />);
