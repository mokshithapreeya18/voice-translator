import { Component, StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "./styles.css";

// If the page itself ever fails to draw, show this instead of an empty white screen. It does not depend on the app's own code.
const CRASH = {
  en: ["Something went wrong with the page.", "Your conversation is not saved. Reload to start again.", "Reload"],
  hi: ["पेज में कुछ गड़बड़ हो गई।", "आपकी बातचीत सहेजी नहीं गई है। दोबारा शुरू करने के लिए पेज फिर से खोलिए।", "फिर से खोलें"],
  te: ["పేజీలో ఏదో తప్పు జరిగింది.", "మీ సంభాషణ సేవ్ కాలేదు. మళ్ళీ మొదలుపెట్టడానికి పేజీని రీలోడ్ చేయండి.", "రీలోడ్"],
};

class Crash extends Component {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(error) { console.error("The page crashed:", error); }
  render() {
    if (!this.state.failed) return this.props.children;
    let code = "en";
    try { const saved = localStorage.getItem("uiLanguage"); code = saved in CRASH ? saved : (navigator.language || "en").slice(0, 2); } catch { /* private mode */ }
    const [title, hint, button] = CRASH[code] || CRASH.en;
    return (
      <main role="alert" style={{ maxWidth: 420, margin: "18vh auto", padding: "0 20px", fontFamily: "system-ui, sans-serif", lineHeight: 1.5, color: "#0d1330" }}>
        <h1 style={{ fontSize: "1.3rem" }}>{title}</h1>
        <p>{hint}</p>
        <button type="button" onClick={() => window.location.reload()} style={{ minHeight: 48, padding: "0 28px", borderRadius: 14, border: 0, background: "#4a4fe8", color: "#fff", fontSize: "1rem", fontWeight: 700 }}>{button}</button>
      </main>
    );
  }
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <Crash>
      <App />
    </Crash>
  </StrictMode>
);
