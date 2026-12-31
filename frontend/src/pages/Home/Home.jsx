import React, { useEffect, useState } from "react";
import Navbar from "../../components/Navbar";
import Footer from "../../components/Footer";
import djangoApi from "../../services/api";
import "./Home.css";
import "../../App.css";
import HeroSection from "./HeroSection";
import AboutSection from "./AboutSection";
import ValuesSection from "./ValuesSection";
import FeaturesSection from "./FeaturesSection";
import TestimonialsSection from "./TestimonialsSection";
import GetInTouchSection from "./GetInTouchSection";
import { sendContactEmail } from "../../services/emailService";

const Home = ({ user }) => {
  const [contactStatus, setContactStatus] = useState("");
  const [contactIsError, setContactIsError] = useState(false);
  const [isSendingContact, setIsSendingContact] = useState(false);

  const [isVisible, setIsVisible] = useState({
    about: false,
    values: false,
    features: false,
    testimonials: false,
  });

  // Reveal observer — adds .is-visible to elements with .reveal class when they scroll into view
  useEffect(() => {
    const obs = new IntersectionObserver(
      (entries) => entries.forEach((e) => {
        if (e.isIntersecting) {
          e.target.classList.add('is-visible');
          obs.unobserve(e.target);
        }
      }),
      { threshold: 0.12 }
    );
    document.querySelectorAll('.reveal').forEach((el) => obs.observe(el));
    return () => obs.disconnect();
  }, []);

  useEffect(() => {
    const createObserver = (id, key) => {
      const el = document.getElementById(id);
      if (!el) return null;
      const obs = new IntersectionObserver(
        ([entry]) => {
          if (entry.isIntersecting) {
            setIsVisible((prev) => ({ ...prev, [key]: true }));
            obs.unobserve(entry.target);
          }
        },
        { threshold: 0.1 },
      );
      obs.observe(el);
      return obs;
    };

    const o1 = createObserver("about", "about");
    const o2 = createObserver("values", "values");
    const o3 = createObserver("features", "features");
    const o4 = createObserver("testimonials", "testimonials");

    return () => {
      if (o1) o1.disconnect();
      if (o2) o2.disconnect();
      if (o3) o3.disconnect();
      if (o4) o4.disconnect();
    };
  }, []);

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
      <Navbar user={user} />

      <main className="main-content">
        <HeroSection user={user} />
        <AboutSection visible={isVisible.about} />
        <ValuesSection visible={isVisible.values} />
        <FeaturesSection visible={isVisible.features} />
        <TestimonialsSection visible={isVisible.testimonials} />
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
};

export default Home;
