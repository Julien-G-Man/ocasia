import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import Navbar from "../../components/Navbar";
import { useAuth } from "../../context/AuthContext";
import djangoApi, { getApiErrorMessage } from "../../services/api";
import RichTextRenderer from "../../utils/richTextRenderer";
import "../../components/StudyUI.css";

const qualityMap = {
  again: 0,
  hard: 3,
  good: 4,
  easy: 5,
};

export default function FlashcardStudy() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();

  const [cards, setCards] = useState([]);
  // The cards still to answer in this session; "Again" adds one back to the end.
  const [queue, setQueue] = useState([]);
  const [isPractice, setIsPractice] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [idx, setIdx] = useState(0);
  const [showAnswer, setShowAnswer] = useState(false);
  const [explanation, setExplanation] = useState("");
  const [isExplaining, setIsExplaining] = useState(false);
  const [isReviewing, setIsReviewing] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!isAuthenticated) {
      navigate("/auth/login");
      return;
    }

    const load = async () => {
      setError("");
      try {
        const res = await djangoApi.get(`/flashcards/deck/${id}/`);
        const all = res.data?.cards || [];
        const due = all.filter((card) => card.due);
        setCards(all);
        setQueue(due.length ? due : all);
        setIsPractice(!due.length);
        setIdx(0);
      } catch (err) {
        console.error("Load study deck failed", err);
        setError(getApiErrorMessage(err, "Failed to load deck for study."));
      } finally {
        setIsLoading(false);
      }
    };

    load();
  }, [id, isAuthenticated, navigate]);

  const current = useMemo(() => queue[idx], [queue, idx]);
  const isFinished = queue.length > 0 && idx >= queue.length;

  const practiseAll = () => {
    setQueue(cards);
    setIsPractice(true);
    setShowAnswer(false);
    setExplanation("");
    setIdx(0);
  };

  const submitReview = async (qualityKey) => {
    if (!current?.id || isReviewing) return;

    setError("");
    setIsReviewing(true);

    try {
      await djangoApi.post("/flashcards/review/", {
        card_id: current.id,
        quality: qualityMap[qualityKey],
      });
      if (qualityKey === "again") setQueue((cardsLeft) => [...cardsLeft, current]);
      setExplanation("");
      setShowAnswer(false);
      setIdx((i) => i + 1);
    } catch (err) {
      console.error("Submit flashcard review failed", err);
      setError(getApiErrorMessage(err, "Failed to save review. Please try again."));
    } finally {
      setIsReviewing(false);
    }
  };

  const explainCurrent = async () => {
    if (!current || isExplaining) return;
    setError("");
    setIsExplaining(true);
    try {
      const res = await djangoApi.post("/flashcards/explain/", {
        question: current.question,
        answer: current.answer,
      });
      setExplanation(res.data?.explanation || "No explanation available.");
    } catch (err) {
      console.error("Explain flashcard failed", err);
      setError(getApiErrorMessage(err, "Failed to generate explanation."));
    } finally {
      setIsExplaining(false);
    }
  };

  return (
    <>
      <Navbar />
      <main className="st-col" style={{ padding: "100px 16px 48px" }}>
        <header className="st-head">
          <div>
            <h1>Study</h1>
            {current && <p>Card {idx + 1} of {queue.length}</p>}
          </div>
          <button type="button" className="st-btn" onClick={() => navigate(`/flashcards/deck/${id}`)}>Back to deck</button>
        </header>

        {!isLoading && !cards.length && !error && <p className="st-muted">No cards to study.</p>}
        {!!error && <div className="st-alert" role="alert">{error}</div>}

        {isFinished && (
          <div className="st-card" style={{ textAlign: "center" }}>
            <h2>Session complete</h2>
            <p className="st-muted">You went through every card.</p>
            <button type="button" className="st-btn is-primary" onClick={practiseAll}>Practise all cards</button>
          </div>
        )}

        {current && (
          <>
            <div className="st-progress"><div style={{ width: `${(idx / queue.length) * 100}%` }} /></div>
            {isPractice && <p className="st-muted">Practice: remembering a card early does not move its next review.</p>}

            <article className="st-card st-study">
              <div className="st-side st-question"><h3>Question</h3><RichTextRenderer text={current.question} /></div>
              {showAnswer && <div className="st-side"><h3>Answer</h3><RichTextRenderer text={current.answer} /></div>}
            </article>

            {!showAnswer ? (
              <button type="button" className="st-btn is-primary is-big" onClick={() => setShowAnswer(true)}>Show answer</button>
            ) : (
              <>
                <p className="st-muted" style={{ textAlign: "center" }}>How well did you remember?</p>
                <div className="st-ratings">
                  <button type="button" className="st-btn is-danger" onClick={() => submitReview("again")} disabled={isReviewing}>Again</button>
                  <button type="button" className="st-btn" onClick={() => submitReview("hard")} disabled={isReviewing}>Hard</button>
                  <button type="button" className="st-btn" onClick={() => submitReview("good")} disabled={isReviewing}>Good</button>
                  <button type="button" className="st-btn is-primary" onClick={() => submitReview("easy")} disabled={isReviewing}>Easy</button>
                </div>
                <button type="button" className="st-link" onClick={explainCurrent} disabled={isExplaining}>
                  {isExplaining ? "Explaining…" : "Explain this card"}
                </button>
                {explanation && (
                  <div className="st-card st-side" style={{ marginTop: 14 }}>
                    <h3>Explanation</h3>
                    <RichTextRenderer text={explanation} />
                  </div>
                )}
              </>
            )}
          </>
        )}
      </main>
    </>
  );
}
