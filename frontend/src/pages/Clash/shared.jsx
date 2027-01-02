/** Pieces used by more than one Clash page. */
import { useState } from "react";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { faCheck } from "@fortawesome/free-solid-svg-icons";
import Medal from "./Medal";

const DJANGO_ROOT_URL = import.meta.env.VITE_DJANGO_API_URL.replace(/\/api\/?$/, "");
const RANK_LABEL = { 1: "1st place", 2: "2nd place", 3: "3rd place" };

export const LETTERS = ["A", "B", "C", "D", "E"];

export function buildWsUrl(code, token) {
  const proto = DJANGO_ROOT_URL.startsWith("https") ? "wss" : "ws";
  const host = DJANGO_ROOT_URL.replace(/^https?:\/\//, "");
  return `${proto}://${host}/ws/clash/${code}/?token=${token}`;
}

export function medalClass(rank) {
  if (rank === 1) return "gold";
  if (rank === 2) return "silver";
  if (rank === 3) return "bronze";
  return "";
}

export function PlayerAvatar({ entry, className = "" }) {
  const [imgFailed, setImgFailed] = useState(false);
  const name = entry.display_name || entry.username;
  if (entry.profile_image && !imgFailed) {
    return (
      <img
        src={entry.profile_image}
        alt={name}
        className={className}
        style={{ objectFit: "cover", borderRadius: "50%" }}
        onError={() => setImgFailed(true)}
      />
    );
  }
  return <div className={className}>{name[0].toUpperCase()}</div>;
}

export function MyResult({ entry, numQuestions }) {
  return (
    <div className={`clash-my-result-card ${entry.rank <= 3 ? "top" : ""}`}>
      <div className="clash-my-result-rank">
        <Medal rank={entry.rank} />
      </div>
      <div>
        <p className="clash-my-result-label">You finished {RANK_LABEL[entry.rank] ?? `#${entry.rank}`}</p>
        <p className="clash-my-result-score">
          {entry.score.toLocaleString()} points · {entry.correct}/{numQuestions} correct
        </p>
      </div>
    </div>
  );
}

/** `rankings` is in finishing order. */
export function Podium({ rankings }) {
  if (rankings.length === 0) return null;
  const [first, second, third] = rankings;
  return (
    <div className="clash-podium">
      {[second, first, third].map((entry, i) => {
        if (!entry) return <div key={i} />;
        const cls = medalClass(entry.rank);
        return (
          <div key={entry.username} className="clash-podium-slot">
            <div className="clash-podium-info">
              <PlayerAvatar entry={entry} className={`clash-podium-avatar ${cls}`} />
              <div className="clash-podium-name">{entry.display_name || entry.username}</div>
              <div className="clash-podium-pts">{entry.score} pts</div>
            </div>
            <div className={`clash-podium-block ${cls}`}>{entry.rank}</div>
          </div>
        );
      })}
    </div>
  );
}

export function Leaderboard({ rankings, myUsername, numQuestions }) {
  return (
    <div className="clash-rankings-card">
      <h3>Leaderboard</h3>
      {rankings.map(entry => {
        const isMe = entry.username === myUsername;
        return (
          <div key={entry.username} className={`clash-ranking-row ${isMe ? "is-me" : ""}`}>
            <div className={`clash-ranking-num ${entry.rank <= 3 ? "top" : ""}`}>
              <Medal rank={entry.rank} />
            </div>
            <PlayerAvatar entry={entry} className="clash-ranking-avatar" />
            <div className="clash-ranking-info">
              <div className="clash-ranking-name">
                {entry.display_name || entry.username}
                {isMe && <span className="clash-you-inline">you</span>}
                {entry.is_host && <span className="clash-host-inline">host</span>}
              </div>
              <div className="clash-ranking-detail">
                {entry.score.toLocaleString()} pts · {entry.correct}/{numQuestions} correct
              </div>
            </div>
            <div className="clash-ranking-score">{entry.score}</div>
          </div>
        );
      })}
    </div>
  );
}

export function AnswerReview({ questions, myAnswers }) {
  if (!questions || questions.length === 0) return null;

  // Build a lookup: q_idx → {correct, points}
  const answerMap = {};
  (myAnswers || []).forEach(a => { answerMap[a.q_idx] = a; });

  return (
    <div className="clash-review-section">
      <h3 className="clash-review-title">Answer Review</h3>
      <div className="clash-review-list">
        {questions.map((q, idx) => {
          const myRecord = answerMap[idx];
          const answered  = myRecord !== undefined;
          const correct   = myRecord?.correct ?? false;
          const pts       = myRecord?.points ?? 0;
          const correctLetter = (q.answer || "").trim().toUpperCase();

          return (
            <div
              key={idx}
              className={`clash-review-item ${answered ? (correct ? "review-correct" : "review-incorrect") : "review-unanswered"}`}
            >
              <div className="clash-review-q-header">
                <span className="clash-review-q-num">Q{idx + 1}</span>
                <span className={`clash-review-verdict ${answered ? (correct ? "verdict-correct" : "verdict-wrong") : "verdict-skipped"}`}>
                  {!answered ? "Not answered" : correct ? `Correct · +${pts} pts` : "Incorrect"}
                </span>
              </div>
              <p className="clash-review-q-text">{q.question}</p>
              <div className="clash-review-options">
                {(q.options || []).map((opt, oi) => {
                  const letter = LETTERS[oi];
                  const isCorrect = letter === correctLetter;
                  return (
                    <div
                      key={oi}
                      className={`clash-review-option ${isCorrect ? "review-option-correct" : ""}`}
                    >
                      <span className="clash-review-option-letter">{letter}</span>
                      {opt}
                      {isCorrect && <span className="clash-review-correct-badge"><FontAwesomeIcon icon={faCheck} /> correct</span>}
                    </div>
                  );
                })}
              </div>
              {q.explanation && (
                <p className="clash-review-explanation">
                  <strong>Explanation: </strong>{q.explanation}
                </p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
