import React, { useState } from "react";
import { Link } from "react-router-dom";

const SUBJECTS = [
  {
    name: "Science",
    question: "You throw a ball straight up. At the very top, what is its acceleration?",
    options: [
      { text: "Zero, because it has stopped", reply: "Suppose nothing were accelerating it there. It isn't moving, so what would it do next?" },
      { text: "9.8 m/s² downward", correct: true, reply: "Yes. It stops for an instant, but gravity never switches off, so its velocity is still changing." },
      { text: "9.8 m/s² upward", reply: "Watch its velocity. Just before the top it is slowing down, so which way is the change?" },
    ],
  },
  {
    name: "Business",
    question: "A company made a profit this year but has run out of cash. How is that possible?",
    options: [
      { text: "It isn't. Profit means there is cash", reply: "Say it sells on credit and the customer pays next year. Is that a sale this year? Is the money in the bank?" },
      { text: "Its profit must be calculated wrongly", reply: "Suppose every figure is right. Can a sale be recorded before the customer has paid?" },
      { text: "Credit sales count before they are paid", correct: true, reply: "Yes. Profit records a sale when it is earned, but cash only moves when someone pays." },
    ],
  },
  {
    name: "Health",
    question: "Which vessels carry oxygen-rich blood back to the heart?",
    options: [
      { text: "Pulmonary veins", correct: true, reply: "Yes. Veins carry blood towards the heart, and these come straight from the lungs." },
      { text: "Pulmonary arteries", reply: "An artery is named for where it goes, not what it carries. Which way do these flow?" },
      { text: "The venae cavae", reply: "They do bring blood back, but from where? Has that blood been through the lungs yet?" },
    ],
  },
];

const STEPS = [
  ["Practise", "Sit the question before you feel ready."],
  ["Understand", "Get it wrong and you're asked a better question, not handed the answer."],
  ["Remember", "It comes back just as it starts to fade."],
];

/** One real question, so a visitor learns something before signing up. The replies are written here. */
export default function AboutSection({ user }) {
  const [subject, setSubject] = useState(SUBJECTS[0]);
  const [picked, setPicked] = useState(null);
  const solved = Boolean(picked?.correct);
  const step = solved ? 2 : picked ? 1 : 0;

  const choose = (next) => {
    setSubject(next);
    setPicked(null);
  };

  return (
    <section id="about" className="home-section home-section--white">
      <div className="container">
        <h2 className="home-statement" data-reveal>
          Think you know it? Try one.
        </h2>
        <div className="learn-split">
          <ol className="learn-steps" data-reveal>
            {STEPS.map(([title, text], i) => (
              <li key={title} aria-current={i === step ? "step" : undefined}>
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ol>

          <div className="learn-card" data-reveal>
            <div className="learn-subjects" role="group" aria-label="Choose a subject">
              {SUBJECTS.map((item) => (
                <button key={item.name} type="button" aria-pressed={item === subject} onClick={() => choose(item)}>
                  {item.name}
                </button>
              ))}
            </div>
            <p className="learn-question">{subject.question}</p>
            <div className="learn-options">
              {subject.options.map((option) => (
                <button
                  key={option.text}
                  type="button"
                  className={picked === option ? (option.correct ? "is-right" : "is-wrong") : undefined}
                  aria-pressed={picked === option}
                  disabled={solved && picked !== option}
                  onClick={() => setPicked(option)}
                >
                  {option.text}
                </button>
              ))}
            </div>

            <div className="learn-reply" aria-live="polite">
              {picked ? (
                <p key={picked.text}>
                  <strong>Socrates</strong>
                  {picked.reply}
                </p>
              ) : (
                <p className="learn-prompt">Pick one. A wrong answer is fine.</p>
              )}
            </div>

            {solved && (
              <div className="learn-after">
                <p>Save it as a flashcard and it returns tomorrow, then six days later, then further apart.</p>
                <div className="home-btns">
                  <Link to={user ? "/flashcards" : "/auth/signup"} className="home-btn home-btn--blue">
                    {user ? "Open flashcards" : "Start free"}
                  </Link>
                  <button type="button" className="learn-again" onClick={() => setPicked(null)}>Try again</button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
