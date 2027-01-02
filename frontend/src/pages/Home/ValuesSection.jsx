import React from "react";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { faBolt, faComments, faGraduationCap, faShareNodes } from "@fortawesome/free-solid-svg-icons";

const TOGETHER = [
  { icon: faBolt, title: "Take up a challenge", desc: "A friend sends you their score. Sit the same questions and see who understood it better." },
  { icon: faShareNodes, title: "Pass it on", desc: "Share a quiz, a deck or a paper that has already been sat, so someone else can learn from it." },
  { icon: faGraduationCap, title: "Find your course", desc: "Practise with what students on your course share. If it isn't listed yet, add it." },
  { icon: faComments, title: "Correct each other", desc: "Spot a wrong answer? Suggest a better one and explain why. Explaining it is learning it." },
];

export default function ValuesSection() {
  return (
    <section id="values" className="home-section home-section--white">
      <div className="container values-split">
        <div className="values-aside">
          <h2 className="boxed-title boxed-title--on-light">
            <span>Nobody gets</span>
            <span>ready alone</span>
          </h2>
          <p className="values-lead">
            The acacia outlasts the drought because its roots go deep. Ours hold each other up.
          </p>
          <div className="home-photo">
            <img src="/assets/discussion.jpg" alt="" loading="lazy" />
          </div>
        </div>
        <div className="values-grid" data-reveal>
          {TOGETHER.map(({ icon, title, desc }) => (
            <article key={title} className="value">
              <span className="value-icon"><FontAwesomeIcon icon={icon} /></span>
              <h3>{title}</h3>
              <p>{desc}</p>
              <FontAwesomeIcon icon={icon} className="value-watermark" />
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
