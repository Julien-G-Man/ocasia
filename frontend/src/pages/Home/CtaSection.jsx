import React from "react";
import { Link } from "react-router-dom";

export default function CtaSection({ user }) {
  return (
    <section className="cta-section">
      <div className="container">
        <div className="cta-card" data-reveal>
          <h2 className="boxed-title">
            <span>Your next exam</span>
            <span>starts here</span>
          </h2>
          <p>Create a free account, or have a look at the past questions first.</p>
          <div className="home-btns">
            <Link to={user ? "/dashboard" : "/auth/signup"} className="home-btn home-btn--blue">
              {user ? "Go to dashboard" : "Sign up free"}
            </Link>
            <Link to="/materials/community" className="home-btn home-btn--light">See past questions</Link>
          </div>
        </div>
      </div>
    </section>
  );
}
