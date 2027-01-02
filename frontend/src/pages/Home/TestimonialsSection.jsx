import React, { useEffect, useRef, useState } from "react";

// Add `photo: "/assets/<file>"` to show that student's picture instead of their initials.
const TESTIMONIALS = [
  {
    quote:
      "Ocasia helped me turn my lecture slides into practice quizzes in seconds. It's an amazing tool!",
    name: "Christopher N",
    title: "Student @ KNUST",
  },
  {
    quote:
      "We did a Clash before our midterms and it got so competitive — people were trash talking in the group chat over quiz scores. Best study session we've ever had.",
    name: "Kwame A",
    title: "Computer Science Student @ KNUST",
  },
  {
    quote:
      "A platform that encourages competitive learning while supporting continuous improvement. I really enjoyed Clash with my friends.",
    name: "Jude Fiadzawoo",
    title: "Computer Science @ KNUST",
  },
];

const initials = (name) => name.split(" ").map((part) => part[0]).join("");

export default function TestimonialsSection() {
  const track = useRef(null);
  const [edge, setEdge] = useState({ start: true, end: false });

  const measure = () => {
    const { scrollLeft, scrollWidth, clientWidth } = track.current;
    setEdge({ start: scrollLeft < 4, end: scrollLeft + clientWidth > scrollWidth - 4 });
  };

  useEffect(() => {
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, []);

  const move = (direction) => {
    const card = track.current.firstElementChild;
    track.current.scrollBy({ left: direction * (card.offsetWidth + 16), behavior: "smooth" });
  };

  return (
    <section id="testimonials" className="home-section home-section--deep">
      <h2 className="testimonials-title" data-reveal>In students' words</h2>

      <div className="testimonials-window" data-more={edge.end ? undefined : ""} data-reveal>
        <div ref={track} className="testimonials-track" onScroll={measure}>
          {TESTIMONIALS.map(({ quote, name, title, photo }) => (
            <figure key={name} className="testimonial">
              <span className="testimonial-mark" aria-hidden="true">“</span>
              <blockquote>{quote}</blockquote>
              <figcaption>
                {photo ? (
                  <img className="testimonial-face" src={photo} alt="" loading="lazy" />
                ) : (
                  <span className="testimonial-face" aria-hidden="true">{initials(name)}</span>
                )}
                <div>
                  <strong>{name}</strong>
                  <span>{title}</span>
                </div>
              </figcaption>
            </figure>
          ))}
        </div>
      </div>

      <div className="testimonials-arrows">
        <button type="button" aria-label="Previous testimonial" disabled={edge.start} onClick={() => move(-1)}>←</button>
        <button type="button" aria-label="Next testimonial" disabled={edge.end} onClick={() => move(1)}>→</button>
      </div>
    </section>
  );
}
