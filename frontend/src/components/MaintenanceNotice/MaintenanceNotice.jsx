import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import djangoApi, { MAINTENANCE_EVENT } from "../../services/api";
import "./MaintenanceNotice.css";

// Readable during maintenance. Every other page is covered for anyone but an admin.
const PUBLIC_PAGES = /^\/($|auth\/|privacy-policy|terms-of-service|cookie-policy|donate)/;

/** Covers the app once the server says it is in maintenance, with the admin's message. */
export default function MaintenanceNotice() {
  const [message, setMessage] = useState("");
  const navigate = useNavigate();
  const { pathname } = useLocation();

  useEffect(() => {
    const show = (event) => setMessage(event.detail);
    window.addEventListener(MAINTENANCE_EVENT, show);
    return () => window.removeEventListener(MAINTENANCE_EVENT, show);
  }, []);

  // Asked on every page, so that pages which don't load anything are covered too.
  useEffect(() => {
    if (PUBLIC_PAGES.test(pathname)) setMessage("");
    else djangoApi.get("/status/").catch(() => {}); // a refusal raises the event above
  }, [pathname]);

  if (!message) return null;

  const goHome = () => {
    setMessage("");
    navigate("/");
  };

  return (
    <div className="maintenance-notice" role="alertdialog" aria-labelledby="maintenance-title">
      <h1 id="maintenance-title">Back soon</h1>
      <p>{message}</p>
      <div className="maintenance-actions">
        <button type="button" onClick={() => window.location.reload()}>Try again</button>
        <button type="button" onClick={goHome}>Back to home</button>
      </div>
    </div>
  );
}
