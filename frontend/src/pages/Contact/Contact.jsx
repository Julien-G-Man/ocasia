import React, { useState } from "react";
import Navbar from "../../components/Navbar";
import Footer from "../../components/Footer";
import djangoApi from "../../services/api";
import { sendContactEmail } from "../../services/emailService";
import GetInTouchSection from "./GetInTouchSection";
import "../Home/Home.css";

export default function Contact() {
  const [contactStatus, setContactStatus] = useState("");
  const [contactIsError, setContactIsError] = useState(false);
  const [isSendingContact, setIsSendingContact] = useState(false);

  const handleContactSubmit = async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const formData = new FormData(form);
    const payload = {
      name: formData.get("name").trim(),
      email: formData.get("email").trim(),
      title: formData.get("title").trim(),
      message: formData.get("message").trim(),
    };

    // The browser checks these lengths too, but it counts surrounding spaces and the server doesn't.
    const short = Object.entries({ name: 2, title: 5, message: 10 })
      .find(([field, min]) => payload[field].length < min);
    if (short) {
      const [field, min] = short;
      setContactIsError(true);
      setContactStatus(`${field === "title" ? "subject" : field} needs at least ${min} characters.`);
      return;
    }

    try {
      setIsSendingContact(true);

      let emailed = false;
      try {
        await sendContactEmail(payload);
        emailed = true;
      } catch (err) {
        console.error("Contact form EmailJS error:", err);
      }

      // Saved for the admin dashboard. The backend emails it if EmailJS couldn't.
      await djangoApi.post("/dashboard/contact/", { ...payload, already_emailed: emailed });

      setContactIsError(false);
      setContactStatus("Thanks for reaching out. We will get back to you soon.");
      form.reset();
    } catch (err) {
      console.error("Contact form error:", err);
      setContactIsError(true);
      // Say what the server objected to, such as a subject that is too short.
      const [field, problem] = Object.entries(err.response?.data ?? {})[0] ?? [];
      setContactStatus(Array.isArray(problem)
        ? `${field}: ${problem[0]}`
        : "We could not send your message right now. Please try again.");
    } finally {
      setIsSendingContact(false);
      setTimeout(() => setContactStatus(""), 3500);
    }
  };

  return (
    <div className="site-wrapper">
      <Navbar />
      <main className="main-content contact-page">
        <GetInTouchSection
          onSubmit={handleContactSubmit}
          contactStatus={contactStatus}
          contactIsError={contactIsError}
          isSendingContact={isSendingContact}
        />
      </main>
      <Footer />
    </div>
  );
}
