import React, { useRef, useState } from "react";
import { Link } from "react-router-dom";

// Put the clip at frontend/public/assets/hero.mp4. The photo shows until it plays, and instead of it
// for anyone saving data or avoiding motion.
const VIDEO = "/assets/hero.mp4";
const POSTER = "/assets/student_desk.webp";

const wantsVideo = () =>
  !navigator.connection?.saveData && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export default function HeroSection({ user }) {
  const video = useRef(null);
  const [withVideo] = useState(wantsVideo);
  const [playing, setPlaying] = useState(false);
  const [started, setStarted] = useState(false);

  const toggle = () => (video.current.paused ? video.current.play() : video.current.pause());

  return (
    <section className="hero">
      <img className="hero-media" src={POSTER} alt="" />
      {withVideo && (
        <video
          ref={video}
          className={`hero-media hero-video${started ? " is-ready" : ""}`}
          src={VIDEO}
          autoPlay
          muted
          loop
          playsInline
          aria-hidden="true"
          onPlay={() => { setStarted(true); setPlaying(true); }}
          onPause={() => setPlaying(false)}
        />
      )}
      <div className="hero-shade" />

      <div className="container hero-content">
        <h1 className="hero-title">
          <span>Learn it well.</span>
          <span>Walk in ready.</span>
        </h1>
        <div className="hero-foot">
          <div>
            <p>
              Practise past questions, get unstuck when a topic won't click, and study alongside
              your coursemates.
            </p>
            <div className="home-btns">
              <Link to={user ? "/dashboard" : "/auth/signup"} className="home-btn home-btn--blue">
                {user ? "Go to dashboard" : "Start free"}
              </Link>
              <a href="#about" className="home-btn home-btn--light">Try a question</a>
            </div>
          </div>
          <p className="hero-note">
            <strong>Ghana &amp; Nigeria</strong>
            Built by students, for the weeks before the exam and the night before it.
          </p>
        </div>
      </div>

      {started && (
        <button type="button" className="hero-pause" onClick={toggle}>
          {playing ? "Pause video" : "Play video"}
        </button>
      )}
    </section>
  );
}
