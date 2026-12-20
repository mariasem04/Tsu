import {StrictMode} from "react";

import {createRoot} from "react-dom/client";

import "./styles.css";

function App() {
  return <main>Сервис просмотра расписания</main>;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
