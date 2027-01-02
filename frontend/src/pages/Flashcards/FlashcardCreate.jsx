import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import AppShell from "../../components/AppShell/AppShell";
import { useAuth } from "../../context/AuthContext";
import djangoApi, { AI_REQUEST, getApiErrorMessage } from "../../services/api";
import { faCloudUploadAlt, faKeyboard } from "@fortawesome/free-solid-svg-icons";
import { DropZone, Segmented, Working, topicFromFile } from "../../components/StudyUI";
import "../Dashboards/Dashboard.css";

const SUBJECT_OPTIONS = [
  "Computer Science",
  "Mathematics",
  "Engineering",
  "Biology",
  "Chemistry",
  "Physics",
  "Economics",
  "History",
  "Programming",
  "Artificial Intelligence",
  "Other",
];

const normalizeCards = (rawCards) => {
  if (Array.isArray(rawCards)) {
    return rawCards
      .map((item) => ({
        question: item.question || item.front || "",
        answer: item.answer || item.back || "",
      }))
      .filter((item) => item.question && item.answer);
  }

  if (typeof rawCards === "string") {
    try {
      return normalizeCards(JSON.parse(rawCards));
    } catch {
      return [];
    }
  }

  return [];
};

export default function FlashcardCreate() {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();

  const [subject, setSubject] = useState("");
  const [customSubject, setCustomSubject] = useState("");
  const [text, setText] = useState("");
  const [prompt, setPrompt] = useState("");
  const [numCards, setNumCards] = useState(10);
  const [difficulty, setDifficulty] = useState("intermediate");
  const [cards, setCards] = useState([]);
  const [isExtracting, setIsExtracting] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState("");
  const [fileNameDisplay, setFileNameDisplay] = useState("");
  const [activeTab, setActiveTab] = useState("fileContent");

  const fileRef = useRef(null);
  const topicIsOwn = useRef(false); // picked or typed by the user, so a file name must not replace it
  const customIsOwn = useRef(false); // typed, so it stays the user's when "Other" is picked again

  useEffect(() => {
    if (!isAuthenticated) navigate("/auth/login");
  }, [isAuthenticated, navigate]);

  const finalSubject = useMemo(
    () => (subject === "Other" ? customSubject.trim() : subject.trim()),
    [subject, customSubject]
  );
  const isProcessing = isExtracting || isGenerating || isSaving;
  const processingMessage = isExtracting
    ? "Extracting text from your file..."
    : isGenerating
      ? "Generating flashcards with AI..."
      : "Saving flashcard deck...";

  const extractText = async (file) => {
    if (!file) return;
    if (isExtracting) return;

    setError("");
    if (file.size > 10 * 1024 * 1024) {
      setError("File is too large. Maximum allowed size is 10MB.");
      return;
    }

    setIsExtracting(true);
    setFileNameDisplay(`${file.name} (${(file.size / 1024 / 1024).toFixed(2)} MB)`);

    const formData = new FormData();
    formData.append("slide_file", file);

    try {
      const res = await djangoApi.post("/flashcards/ajax-extract-text/", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setText(res.data?.text || "");
      setActiveTab("textContent");
      if (!topicIsOwn.current) {
        setSubject("Other");
        customIsOwn.current = false;
        setCustomSubject(topicFromFile(file.name));
      }
    } catch (err) {
      console.error("Flashcard text extraction failed", err);
      setError(getApiErrorMessage(err, "Failed to extract text from file."));
    } finally {
      setIsExtracting(false);
    }
  };

  const generate = async (e) => {
    e.preventDefault();
    if (isGenerating) return;
    setError("");

    if (!finalSubject || text.trim().length < 30) {
      setError("Please provide a subject and at least 30 characters of study text.");
      return;
    }

    const boundedNumCards = Math.max(1, Math.min(25, Number(numCards) || 10));
    if (boundedNumCards !== Number(numCards)) {
      setNumCards(boundedNumCards);
    }

    if (prompt.trim().length > 1500) {
      setError("Prompt is too long. Maximum allowed length is 1500 characters.");
      return;
    }

    setIsGenerating(true);
    try {
      const res = await djangoApi.post("/flashcards/generate/", {
        subject: finalSubject,
        text,
        prompt: prompt.trim(),
        num_cards: boundedNumCards,
        difficulty,
      }, AI_REQUEST);

      const generated = normalizeCards(res.data?.cards);
      if (!generated.length) {
        setCards([]);
        setError("AI returned an invalid flashcards response. Please try again.");
      } else {
        await saveDeck(generated);
      }
    } catch (err) {
      console.error("Flashcard generation failed", err);
      const message = getApiErrorMessage(err, "Flashcard generation failed.");
      setCards([]);
      setError(message);
    } finally {
      setIsGenerating(false);
    }
  };

  // Saved as soon as they exist, so the answers are not read before studying.
  const saveDeck = async (toSave) => {
    setCards(toSave); // kept in case saving fails
    setError("");
    setIsSaving(true);

    try {
      const res = await djangoApi.post("/flashcards/save/", {
        subject: finalSubject || "Flashcards",
        cards: toSave,
      });
      const deckId = res.data?.deck_id;
      if (!deckId) throw new Error("No deck was returned.");
      navigate(`/flashcards/deck/${deckId}`);
    } catch (err) {
      console.error("Save flashcard deck failed", err);
      setError(getApiErrorMessage(err, "Failed to save deck."));
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <AppShell>
      {isProcessing && <Working message={processingMessage} />}
      <main className="db-main">
        <div className="st-col">
          <header className="st-head">
            <div>
              <h1>Create flashcards</h1>
              <p>Turn your notes into a deck you can study.</p>
            </div>
            <button type="button" className="st-btn" onClick={() => navigate("/flashcards")}>My decks</button>
          </header>

          {error && <div className="st-alert" role="alert">{error}</div>}

          {cards.length && !isProcessing ? (
            <div className="st-card" style={{ textAlign: "center" }}>
              <h2>Your {cards.length} cards are not saved yet</h2>
              <button type="button" className="st-btn is-primary" onClick={() => saveDeck(cards)}>Try saving again</button>
              <button type="button" className="st-link" onClick={() => setCards([])}>Start over</button>
            </div>
          ) : (
            <form onSubmit={generate} noValidate>
              <section className="st-card">
                <h2>Study material</h2>
                <Segmented label="Material source" value={activeTab} onChange={setActiveTab} options={[
                  ["fileContent", "File", faCloudUploadAlt],
                  ["textContent", "Text", faKeyboard],
                ]} />
                {activeTab === "fileContent" ? (
                  <div>
                    <DropZone inputRef={fileRef} accept=".pdf,.docx,.pptx,.txt" onFile={extractText}
                      busy={isExtracting} fileName={fileNameDisplay} hint="PDF, DOCX, PPTX or TXT, up to 10 MB" />
                  </div>
                ) : (
                  <div>
                    <textarea className="st-input is-tall" aria-label="Study text" value={text}
                      onChange={(e) => setText(e.target.value)} placeholder="Paste your notes here…" />
                  </div>
                )}
              </section>

              <section className="st-card">
                <h2>Your deck</h2>
                <label className="st-field">
                  <span>Subject</span>
                  <select className="st-input" value={subject} onChange={(e) => { topicIsOwn.current = e.target.value === "Other" ? customIsOwn.current : e.target.value !== ""; setSubject(e.target.value); }}>
                    <option value="">Select a subject</option>
                    {SUBJECT_OPTIONS.map((s) => <option key={s} value={s}>{s}</option>)}
                  </select>
                </label>
                {subject === "Other" && (
                  <input className="st-input" style={{ marginTop: 10 }} aria-label="Your subject"
                    value={customSubject} onChange={(e) => { topicIsOwn.current = customIsOwn.current = e.target.value !== ""; setCustomSubject(e.target.value); }} placeholder="Your subject" />
                )}
                <div className="st-field">
                  <span>Number of cards</span>
                  <Segmented label="Number of cards" value={Number(numCards)} onChange={setNumCards}
                    options={[5, 10, 15, 20, 25].map((n) => [n, n])} />
                </div>
                <div className="st-field">
                  <span>Difficulty</span>
                  <Segmented label="Difficulty" value={difficulty} onChange={setDifficulty} options={[
                    ["beginner", "Beginner"], ["intermediate", "Intermediate"], ["exam", "Exam"],
                  ]} />
                </div>
                <label className="st-field">
                  <span>Anything else? (optional)</span>
                  <textarea className="st-input" value={prompt} maxLength={1500} onChange={(e) => setPrompt(e.target.value)}
                    placeholder="e.g. Focus on definitions" />
                </label>
              </section>

              <button className="st-btn is-primary is-big" type="submit" disabled={isProcessing}>
                Generate flashcards
              </button>
            </form>
          )}
        </div>
      </main>
    </AppShell>
  );
}
