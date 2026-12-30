import { Component, StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "./styles.css";
import "./theme.css";
import "./look.css";
import "./designs3.css";
import "./designs5.css";
import "./designs.js";
import "./stage3.js";

// If the page itself ever fails to draw, show this instead of an empty white screen. It does not depend on the app's own code.
const CRASH = {
  en: ["Something went wrong with the page.", "Your conversation is not saved. Reload to start again.", "Reload"],
  hi: ["à¤ªà¥‡à¤œ à¤®à¥‡à¤‚ à¤•à¥à¤› à¤—à¤¡à¤¼à¤¬à¤¡à¤¼ à¤¹à¥‹ à¤—à¤ˆà¥¤", "à¤†à¤ªà¤•à¥€ à¤¬à¤¾à¤¤à¤šà¥€à¤¤ à¤¸à¤¹à¥‡à¤œà¥€ à¤¨à¤¹à¥€à¤‚ à¤—à¤ˆ à¤¹à¥ˆà¥¤ à¤¦à¥‹à¤¬à¤¾à¤°à¤¾ à¤¶à¥à¤°à¥‚ à¤•à¤°à¤¨à¥‡ à¤•à¥‡ à¤²à¤¿à¤ à¤ªà¥‡à¤œ à¤«à¤¿à¤° à¤¸à¥‡ à¤–à¥‹à¤²à¤¿à¤à¥¤", "à¤«à¤¿à¤° à¤¸à¥‡ à¤–à¥‹à¤²à¥‡à¤‚"],
  te: ["à°ªà±‡à°œà±€à°²à±‹ à°à°¦à±‹ à°¤à°ªà±à°ªà± à°œà°°à°¿à°—à°¿à°‚à°¦à°¿.", "à°®à±€ à°¸à°‚à°­à°¾à°·à°£ à°¸à±‡à°µà± à°•à°¾à°²à±‡à°¦à±. à°®à°³à±à°³à±€ à°®à±Šà°¦à°²à±à°ªà±†à°Ÿà±à°Ÿà°¡à°¾à°¨à°¿à°•à°¿ à°ªà±‡à°œà±€à°¨à°¿ à°°à±€à°²à±‹à°¡à± à°šà±‡à°¯à°‚à°¡à°¿.", "à°°à±€à°²à±‹à°¡à±"],
};

class Crash extends Component {
  state = { failed: false, detail: "" };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(error, info) {
    console.error("The page crashed:", error);
    // Keep what went wrong so it can be read on the crash screen and sent to the developer (it was invisible before).
    let detail = "";
    try { detail = `${new Date().toISOString()}\n${error && error.stack ? error.stack : String(error)}\n${info && info.componentStack ? info.componentStack.split("\n").slice(0, 8).join("\n") : ""}`.slice(0, 2500); } catch { /* ignore */ }
    try { localStorage.setItem("lastCrash", detail); } catch { /* private mode or full */ }
    this.setState({ detail });
  }
  render() {
    if (!this.state.failed) return this.props.children;
    let code = "en";
    try { const saved = localStorage.getItem("uiLanguage"); code = saved in CRASH ? saved : (navigator.language || "en").slice(0, 2); } catch { /* private mode */ }
    const [title, hint, button] = CRASH[code] || CRASH.en;
    return (
      <main role="alert" style={{ fontFamily: "system-ui, sans-serif", lineHeight: 1.5, color: "#f3f4ff", background: "#0d1330", minHeight: "100vh", boxSizing: "border-box", position: "fixed", inset: 0, maxWidth: "none", margin: 0, padding: "18vh 20px 0" }}>
        <div style={{ maxWidth: 420, margin: "0 auto" }}>
        <h1 style={{ fontSize: "1.3rem" }}>{title}</h1>
        <p>{hint}</p>
        <button type="button" onClick={() => window.location.reload()} style={{ minHeight: 48, padding: "0 28px", borderRadius: 14, border: 0, background: "#4a4fe8", color: "#fff", fontSize: "1rem", fontWeight: 700 }}>{button}</button>
        {this.state.detail ? (
          <details style={{ marginTop: 24, fontSize: "0.8rem", opacity: 0.85 }}>
            <summary>Details</summary>
            <pre style={{ whiteSpace: "pre-wrap", wordBreak: "break-word", maxHeight: 220, overflow: "auto" }}>{this.state.detail}</pre>
            <button type="button" onClick={() => { try { navigator.clipboard.writeText(this.state.detail); } catch { /* ignore */ } }} style={{ minHeight: 40, padding: "0 16px", borderRadius: 10, border: "1px solid #8a8fe8", background: "transparent", color: "#f3f4ff" }}>Copy</button>
          </details>
        ) : null}
        </div>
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
