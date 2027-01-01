import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import AppShell from "../../components/AppShell/AppShell";
import { useAuth } from "../../context/AuthContext";
import djangoApi from "../../services/api";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { faPlus, faTrash } from "@fortawesome/free-solid-svg-icons";
import "../../components/StudyUI.css";
import "../Dashboards/Dashboard.css";

export default function FlashcardDecks() {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const [decks, setDecks] = useState([]);
  const [loading, setLoading] = useState(true);

  const loadDecks = useCallback(async () => {
    setLoading(true);
    try {
      const res = await djangoApi.get("/flashcards/decks/");
      setDecks(res.data?.decks || []);
    } catch (err) {
      console.error("Load flashcard decks failed", err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isAuthenticated) {
      navigate("/auth/login");
      return;
    }
    loadDecks();
  }, [isAuthenticated, navigate, loadDecks]);

  const handleDelete = async (deckId) => {
    if (!window.confirm("Delete this deck?")) return;
    try {
      await djangoApi.delete(`/flashcards/decks/${deckId}/`);
      setDecks((prev) => prev.filter((d) => d.id !== deckId));
    } catch (err) {
      console.error("Delete flashcard deck failed", err);
    }
  };

  const totalDue = decks.reduce((sum, d) => sum + (d.due_today || 0), 0);

  return (
    <AppShell>
      <main className="db-main">
        <div className="st-col">
          <header className="st-head">
            <div>
              <h1>Flashcards</h1>
              <p>
                {decks.length} deck{decks.length !== 1 ? "s" : ""}
                {totalDue > 0 ? ` · ${totalDue} cards due today` : ""}
              </p>
            </div>
            <button type="button" className="st-btn is-primary" onClick={() => navigate("/flashcards/create")}>
              <FontAwesomeIcon icon={faPlus} /> New deck
            </button>
          </header>

          {loading ? (
            <p className="st-muted">Loading decks…</p>
          ) : !decks.length ? (
            <div className="st-card" style={{ textAlign: "center" }}>
              <h2>No decks yet</h2>
              <p className="st-muted">Make your first one from your notes or a file.</p>
              <button type="button" className="st-btn is-primary" onClick={() => navigate("/flashcards/create")}>
                Create a deck
              </button>
            </div>
          ) : (
            <div className="st-decks">
              {decks.map((deck) => (
                <article className="st-card" key={deck.id}>
                  <h2>{deck.title}</h2>
                  <span className="st-muted">{deck.card_count || 0} card{(deck.card_count || 0) !== 1 ? "s" : ""}</span>
                  {deck.due_today > 0 && <span className="st-pill">{deck.due_today} due today</span>}
                  <div className="st-row">
                    <button type="button" className="st-btn is-primary" onClick={() => navigate(`/flashcards/study/${deck.id}`)}>
                      Study
                    </button>
                    <button type="button" className="st-btn" onClick={() => navigate(`/flashcards/deck/${deck.id}`)}>
                      View
                    </button>
                    <button type="button" className="st-btn is-danger" aria-label={`Delete ${deck.title}`}
                      onClick={() => handleDelete(deck.id)}>
                      <FontAwesomeIcon icon={faTrash} />
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      </main>
    </AppShell>
  );
}
