import React from "react";

export default function GetInTouchSection({ onSubmit, contactStatus, contactIsError, isSendingContact }) {
  return (
    <section className="home-engagement-section">
      <div className="container">
        <div className="home-engagement-grid">
          <div className="home-contact-intro">
            <h1 className="boxed-title">
              <span>Need a hand?</span>
              <span>Talk to us</span>
            </h1>
            <p>Found a bug or want a feature? Send a message and the Ocasia team will reply.</p>
          </div>

          <form className="home-contact-shell" onSubmit={onSubmit}>
            <div className="home-contact-form">
              <div className="home-contact-field-grid">
                <label className="home-contact-field">
                  <span className="home-contact-label">Full Name</span>
                  <input type="text" name="name" minLength={2} maxLength={120} placeholder="John Doe" required />
                </label>
                <label className="home-contact-field">
                  <span className="home-contact-label">Email Address</span>
                  <input type="email" name="email" maxLength={254} placeholder="john@example.com" required />
                </label>
              </div>
              <label className="home-contact-field">
                <span className="home-contact-label">Subject</span>
                <input type="text" name="title" minLength={5} maxLength={180} placeholder="General inquiry, feature request..." required />
              </label>
              <label className="home-contact-field">
                <span className="home-contact-label">Message</span>
                <textarea name="message" minLength={10} maxLength={5000} rows="3" placeholder="How can we help you?" required />
              </label>
              <button type="submit" disabled={isSendingContact}>
                {isSendingContact ? "Sending..." : "Send Message"}
              </button>
              {contactStatus && (
                <p className={`home-contact-status${contactIsError ? " home-contact-status--error" : ""}`}>
                  {contactStatus}
                </p>
              )}
            </div>
          </form>
        </div>
      </div>
    </section>
  );
}
