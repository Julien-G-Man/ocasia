import React, { useEffect } from "react";
import Navbar from "../../components/Navbar";
import Footer from "../../components/Footer";
import { useAuth } from "../../context/AuthContext";
import "./Home.css";
import "../../App.css";
import HeroSection from "./HeroSection";
import AboutSection from "./AboutSection";
import ValuesSection from "./ValuesSection";
import FeaturesSection from "./FeaturesSection";
import TestimonialsSection from "./TestimonialsSection";
import CtaSection from "./CtaSection";
import FaqSection from "./FaqSection";

const Home = () => {
  const { user } = useAuth();

  // Sections marked data-reveal rise into place as they scroll into view.
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      }),
      { threshold: 0.15 },
    );
    document.querySelectorAll("[data-reveal]").forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, []);

  return (
    <div className="site-wrapper">
      <Navbar user={user} />

      <main className="main-content">
        <HeroSection user={user} />
        <AboutSection user={user} />
        <FeaturesSection user={user} />
        <ValuesSection />
        <TestimonialsSection />
        <FaqSection />
        <CtaSection user={user} />
      </main>

      <Footer />
    </div>
  );
};

export default Home;
