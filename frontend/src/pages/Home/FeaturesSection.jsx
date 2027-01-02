import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

const FEATURES = [
  { to: "/quiz/create", image: "quizzes.jpg", title: "Practise", action: "Start practising",
    description: "Past questions for your course and quizzes from your own slides, with the reasoning behind the answers." },
  { to: "/ai-tutor", image: "ai-tutor.jpg", title: "Understand", action: "Ask Socrates",
    description: "Stuck? Socrates asks you questions back, so the answer is one you worked out yourself." },
  { to: "/flashcards", image: "flashcards.jpeg", title: "Remember", action: "Open flashcards",
    description: "Turn what you learn into cards that come back before you forget them." },
  { to: "/clash", image: "clash-vs.jpg", title: "Challenge", action: "Start a Clash",
    description: "Send a friend your score and dare them to beat it, or go head to head live with up to 20 players." },
  { to: "/materials/community", image: "steam.jpg", title: "Share", action: "Browse the library",
    description: "Pass on the notes, quizzes and past papers that helped you, so the next student starts further ahead." },
  { to: "/dashboard", image: "improve-performance.jpg", title: "Improve", action: "See your progress",
    description: "Know which topics you keep missing and go straight back to them." },
];

const number = (i) => String(i + 1).padStart(2, "0");

/** Pinned while it is scrolled through: each stretch of scrolling brings up the next feature. */
export default function FeaturesSection({ user }) {
  const section = useRef(null);
  const [active, setActive] = useState(0);

  useEffect(() => {
    const follow = () => {
      const { top, height } = section.current.getBoundingClientRect();
      const progress = Math.min(Math.max(-top / (height - window.innerHeight), 0), 0.999);
      setActive(Math.floor(progress * FEATURES.length));
    };
    follow();
    window.addEventListener("scroll", follow, { passive: true });
    window.addEventListener("resize", follow);
    return () => {
      window.removeEventListener("scroll", follow);
      window.removeEventListener("resize", follow);
    };
  }, []);

  // Scrolls to the middle of that feature's stretch, so the scroll position and the card agree.
  const show = (i) => {
    const { top, height } = section.current.getBoundingClientRect();
    const stretch = (height - window.innerHeight) / FEATURES.length;
    window.scrollTo({ top: window.scrollY + top + stretch * (i + 0.5), behavior: "smooth" });
  };

  return (
    <section
      id="features"
      ref={section}
      className="work"
      style={{ height: `${100 + FEATURES.length * 60}vh` }}
    >
      <div className="work-pin">
        <div className="container work-grid">
          <div>
            <h2 className="work-title">How you get ready</h2>
            <ol className="work-list">
              {FEATURES.map(({ title }, i) => (
                <li key={title}>
                  <button type="button" aria-current={i === active} onClick={() => show(i)}>
                    <span>{number(i)}</span>
                    {title}
                  </button>
                </li>
              ))}
            </ol>
            <Link to={user ? "/dashboard" : "/auth/signup"} className="work-all">
              {user ? "Open dashboard" : "Start free"} ↗
            </Link>
          </div>

          <div className="work-stage">
            {FEATURES.map(({ to, image, title, action, description }, i) => (
              <article
                key={title}
                className="work-card"
                style={{ transform: `translateY(${(i - active) * 104}%)` }}
                inert={i !== active}
              >
                <img src={`/assets/${image}`} alt="" />
                <div>
                  <h3>{title}</h3>
                  <p>{description}</p>
                  <Link to={to}>{action} →</Link>
                </div>
              </article>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
