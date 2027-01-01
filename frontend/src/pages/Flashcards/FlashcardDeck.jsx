import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import AppShell from "../../components/AppShell/AppShell";
import { useAuth } from "../../context/AuthContext";
import djangoApi, { getApiErrorMessage } from "../../services/api";
import RichTextRenderer from "../../utils/richTextRenderer";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { faBook, faTrash, faArrowLeft } from "@fortawesome/free-solid-svg-icons";
import "../../components/StudyUI.css";
import "../Dashboards/Dashboard.css";

export default function FlashcardDeck() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();

  const [title, setTitle] = useState("");
  const [cards, setCards] = useState([]);
  const [loading, setLoading] = useState(true);
  const [explainingId, setExplainingId] = useState(null);
  const [explanations, setExplanations] = useState({});
  // Answers start hidden so the student can try to recall them first.
  const [revealed, setRevealed] = useState({});
  const [error, setError] = useState("");
  const [editingId, setEditingId] = useState(null);
  const [editQuestion, setEditQuestion] = useState("");
  const [editAnswer, setEditAnswer] = useState("");
  const [deletingId, setDeletingId] = useState(null);

  useEffect(() => {
    if (!isAuthenticated) {
      navigate("/auth/login");
      return;
    }

    const load = async () => {
      setLoading(true);
      setError("");
      try {
        const res = await djangoApi.get(`/flashcards/deck/${id}/`);
        setCards(res.data?.cards || []);
        setTitle(res.data?.title || res.data?.subject || "");
      } catch (err) {
        console.error("Load flashcard deck failed", err);
        setError(getApiErrorMessage(err, "Failed to load deck."));
      } finally {
        setLoading(false);
      }
    };

    load();
  }, [id, isAuthenticated, navigate]);

  const deleteDeck = async () => {
    if (!window.confirm("Delete this deck?")) return;
    setError("");
    try {
      await djangoApi.delete(`/flashcards/deck/${id}/`);
      navigate("/flashcards");
    } catch (err) {
      console.error("Delete flashcard deck failed", err);
      setError(getApiErrorMessage(err, "Failed to delete deck."));
    }
  };

  const explainCard = async (card) => {
    if (!card?.id) return;
    if (explainingId === card.id) return;
    if (explanations[card.id]) return;

    setError("");
    setExplainingId(card.id);
    try {
      const res = await djangoApi.post("/flashcards/explain/", {
        card_id: card.id,
      });
      const text = res.data?.explanation || "No explanation available.";
      setExplanations((prev) => ({ ...prev, [card.id]: text }));
    } catch (err) {
      console.error("Explain flashcard failed", err);
      setError(getApiErrorMessage(err, "Failed to explain flashcard."));
    } finally {
      setExplainingId(null);
    }
  };

  const startEdit = (card) => {
    setEditingId(card.id);
    setEditQuestion(card.question);
    setEditAnswer(card.answer);
    setError("");
  };

  const cancelEdit = () => {
    setEditingId(null);
    setEditQuestion("");
    setEditAnswer("");
  };

  const saveEdit = async (cardId) => {
    if (!editQuestion.trim() || !editAnswer.trim()) {
      setError("Question and answer cannot be empty.");
      return;
    }

    setError("");
    try {
      const res = await djangoApi.post("/flashcards/cards/update/", {
        card_id: cardId,
        question: editQuestion.trim(),
        answer: editAnswer.trim(),
      });
      
      setCards(prev => prev.map(c => 
        c.id === cardId ? { ...c, question: res.data.card.question, answer: res.data.card.answer } : c
      ));
      
      // Clear cached explanation since card changed
      setExplanations(prev => {
        const updated = { ...prev };
        delete updated[cardId];
        return updated;
      });
      
      cancelEdit();
    } catch (err) {
      console.error("Update flashcard failed", err);
      setError(getApiErrorMessage(err, "Failed to update card."));
    }
  };

  const deleteCard = async (cardId) => {
    if (!window.confirm("Delete this card?")) return;
    if (deletingId) return;

    setError("");
    setDeletingId(cardId);
    try {
      await djangoApi.delete(`/flashcards/cards/${cardId}/delete/`);
      setCards(prev => prev.filter(c => c.id !== cardId));
      setExplanations(prev => {
        const updated = { ...prev };
        delete updated[cardId];
        return updated;
      });
    } catch (err) {
      console.error("Delete flashcard failed", err);
      setError(getApiErrorMessage(err, "Failed to delete card."));
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <AppShell>
      <main className="db-main">
        <div className="st-col">
          <header className="st-head">
            <div>
              <h1>{title || "Flashcard deck"}</h1>
              <p>{cards.length} card{cards.length !== 1 ? "s" : ""}</p>
            </div>
            <div className="st-row">
              <button type="button" className="st-btn" onClick={() => navigate("/flashcards")}>
                <FontAwesomeIcon icon={faArrowLeft} /> All decks
              </button>
              <button type="button" className="st-btn is-primary" onClick={() => navigate(`/flashcards/study/${id}`)}>
                <FontAwesomeIcon icon={faBook} /> Study
              </button>
              <button type="button" className="st-btn is-danger" onClick={deleteDeck} aria-label="Delete deck">
                <FontAwesomeIcon icon={faTrash} />
              </button>
            </div>
          </header>

          {loading && <p className="st-muted">Loading cards…</p>}
          {!loading && error && <div className="st-alert" role="alert">{error}</div>}
          {!loading && !cards.length && !error && <p className="st-muted">No cards in this deck.</p>}

          {cards.map((card, idx) => (
            <article key={card.id} className="st-card">
              {editingId === card.id ? (
                <>
                  <label className="st-field">
                    <span>Question</span>
                    <textarea className="st-input" value={editQuestion} onChange={(e) => setEditQuestion(e.target.value)} />
                  </label>
                  <label className="st-field">
                    <span>Answer</span>
                    <textarea className="st-input" value={editAnswer} onChange={(e) => setEditAnswer(e.target.value)} />
                  </label>
                  <div className="st-row">
                    <button type="button" className="st-btn is-primary" onClick={() => saveEdit(card.id)}>Save</button>
                    <button type="button" className="st-btn" onClick={cancelEdit}>Cancel</button>
                  </div>
                </>
              ) : (
                <>
                  <div className="st-side st-question"><h3>Question {idx + 1}</h3><RichTextRenderer text={card.question} /></div>
                  {revealed[card.id] && (
                    <>
                      <div className="st-side"><h3>Answer</h3><RichTextRenderer text={card.answer} /></div>
                      {explanations[card.id] && (
                        <div className="st-side"><h3>Explanation</h3><RichTextRenderer text={explanations[card.id]} /></div>
                      )}
                    </>
                  )}
                  <div className="st-row">
                    <button type="button" className="st-btn" aria-expanded={!!revealed[card.id]}
                      onClick={() => setRevealed((prev) => ({ ...prev, [card.id]: !prev[card.id] }))}>
                      {revealed[card.id] ? "Hide answer" : "Show answer"}
                    </button>
                    {revealed[card.id] && (
                      <button type="button" className="st-btn" onClick={() => explainCard(card)}
                        disabled={explainingId === card.id}>
                        {explainingId === card.id ? "Explaining…" : "Explain"}
                      </button>
                    )}
                    <button type="button" className="st-btn" onClick={() => startEdit(card)}>Edit</button>
                    <button type="button" className="st-btn is-danger" onClick={() => deleteCard(card.id)}
                      disabled={deletingId === card.id}>
                      {deletingId === card.id ? "Deleting…" : "Delete"}
                    </button>
                  </div>
                </>
              )}
            </article>
          ))}
        </div>
      </main>
    </AppShell>
  );
}
