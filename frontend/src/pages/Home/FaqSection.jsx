import React from "react";
import { Link } from "react-router-dom";

const QUESTIONS = [
  ["Which past questions can be shared?", "Only papers that have already been sat. Current or leaked papers aren't allowed, and anyone can report one."],
  ["Is my university covered?", "We're starting with universities in Ghana and Nigeria. If your course isn't listed, you can add it."],
  ["Do I need an account to take a challenge?", "Yes. It's free, and it keeps your score and the topics you missed."],
  ["Will Socrates just give me the answer?", "Not straight away. It asks questions that lead you there, so it stays with you."],
  ["What can I upload?", "PDF, Word (.docx), PowerPoint (.pptx) and text files, up to 10 MB each."],
  ["How does Clash work?", "One person creates a room and shares the code. Up to 20 players answer the same questions live."],
];

export default function FaqSection() {
  return (
    <section id="faq" className="home-section home-section--mist">
      <div className="container faq-split">
        <div className="faq-intro" data-reveal>
          <h2 className="home-heading">Questions students ask</h2>
          <p>Didn't find yours?</p>
          <Link to="/contact" className="home-btn home-btn--blue">Contact us</Link>
        </div>
        <div>
          {QUESTIONS.map(([question, answer]) => (
            <details key={question} className="faq" data-reveal>
              <summary>{question}</summary>
              <p>{answer}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}
