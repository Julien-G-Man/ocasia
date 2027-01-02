import React from "react";
import { useState } from "react";
import { Link } from "react-router-dom";
import djangoApi from "../services/api";
import "../App.css";

const COLUMNS = [
  ["Study", [["Quiz", "/quiz/create"], ["Socrates", "/ai-tutor"], ["Flashcards", "/flashcards"]]],
  ["Together", [["Clash", "/clash"], ["Shared library", "/materials/community"]]],
  ["Ocasia", [["Home", "/"], ["Contact", "/contact"], ["Donate", "/donate"]]],
  ["Legal", [["Privacy Policy", "/privacy-policy"], ["Terms of Service", "/terms-of-service"], ["Cookie Policy", "/privacy-policy#cookies"]]],
];

const SOCIALS = [
  ["Instagram", "https://www.instagram.com/ocasia.app", "instagram"],
  ["LinkedIn", "https://www.linkedin.com/company/ocasia-app", "linkedin"],
  ["Facebook", "https://www.facebook.com/people/LamlaAI/61578006032583/", "facebook"],
  ["X/Twitter", "https://x.com/lamla.ai", "twitter"],
];

const Footer = () => {
  const [newsletterStatus, setNewsletterStatus] = useState("");
  const [isSubscribing, setIsSubscribing] = useState(false);

  const handleNewsletterSubmit = async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const formData = new FormData(form);

    try {
      setIsSubscribing(true);
      await djangoApi.post("/dashboard/newsletter/", {
        email: formData.get("newsletter_email"),
      });
      setNewsletterStatus("Subscribed. You will receive updates soon.");
      form.reset();
    } catch (err) {
      console.error("Newsletter subscribe error:", err);
      setNewsletterStatus("Subscription failed. Please try again.");
    } finally {
      setIsSubscribing(false);
      setTimeout(() => setNewsletterStatus(""), 3500);
    }
  };

  return (
    <footer className="main-footer">
      <div className="footer-grid">
        <div className="footer-side">
          <div className="footer-col footer-contact">
            <h3>Contact us</h3>
            <ul>
              <li><a href="mailto:lamlaaiteam@gmail.com">lamlaaiteam@gmail.com</a></li>
              <li><a href="tel:+233509341251">+233 50 934 1251</a></li>
            </ul>
          </div>
          <div className="footer-col footer-form-col">
            <h3>Newsletter</h3>
            <p className="footer-newsletter-text">Get product updates, study tips, and feature announcements.</p>
            <form className="footer-newsletter-bar" onSubmit={handleNewsletterSubmit}>
              <input type="email" name="newsletter_email" placeholder="Enter your email address" required />
              <button type="submit" disabled={isSubscribing}>
                {isSubscribing ? "Subscribing..." : "Subscribe"}
              </button>
            </form>
            {newsletterStatus && <p className="footer-form-status">{newsletterStatus}</p>}
          </div>
        </div>

        <div className="social-icons">
          {SOCIALS.map(([label, href, icon]) => (
            <a key={label} href={href} className="social-icon" aria-label={label}>
              <img src={`https://staticassets.netlify.app/public/icons/social/${icon}.png`} alt="" />
            </a>
          ))}
        </div>

        <nav className="footer-links" aria-label="Footer">
          {COLUMNS.map(([heading, links]) => (
            <div key={heading} className="footer-col">
              <h3>{heading}</h3>
              <ul>
                {links.map(([text, to]) => (
                  <li key={to}><Link to={to}>{text}</Link></li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
      </div>

      <div className="footer-bottom">
        <p>&copy; {new Date().getFullYear()} Ocasia. Learn it well. Walk in ready.</p>
      </div>
    </footer>
  );
};

export default Footer;
