import { useState, useEffect, useRef } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import AppShell from "../../components/AppShell/AppShell";
import "./Clash.css";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { faCloudUploadAlt, faKeyboard, faUser, faUsers } from "@fortawesome/free-solid-svg-icons";
import { DropZone, Segmented, Working, topicFromFile } from "../../components/StudyUI";

const DJANGO_API_URL = import.meta.env.VITE_DJANGO_API_URL;

export default function ClashCreate() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const token = localStorage.getItem("auth_token");
  const fileInputRef = useRef(null);
  const autoTopic = useRef("");

  useEffect(() => {
    if (!token) navigate("/auth/login");
  }, []); // eslint-disable-line

  const prefillCode = searchParams.get("join")?.toUpperCase() ?? "";
  const [tab, setTab] = useState(prefillCode ? "join" : "host");

  // Host form
  const [subject, setSubject] = useState("");
  const [difficulty, setDifficulty] = useState("medium");
  const [numQuestions, setNumQuestions] = useState(10);
  const [timePerQuestion, setTimePerQuestion] = useState(20);

  // Source material tabs
  const [sourceTab, setSourceTab] = useState("file");
  const [studyText, setStudyText] = useState("");
  const [fileName, setFileName] = useState("");
  const [isExtracting, setIsExtracting] = useState(false);

  // Join form
  const [joinCode, setJoinCode] = useState(prefillCode);

  const [loading, setLoading] = useState(false);
  const [loadingMsg, setLoadingMsg] = useState("");
  const [error, setError] = useState("");

  async function extractFile(file) {
    if (!file) return;
    setFileName(`${file.name} (${(file.size / 1024 / 1024).toFixed(2)} MB)`);
    setIsExtracting(true);
    setStudyText("");
    const formData = new FormData();
    formData.append("slide_file", file);
    try {
      const res = await fetch(`${DJANGO_API_URL}/clash/ajax-extract-text/`, {
        method: "POST",
        headers: { Authorization: `Token ${token}` },
        body: formData,
      });
      const data = await res.json();
      if (data.text) {
        setStudyText(data.text);
        setSourceTab("text");
        // Replace the topic only if it is empty or came from an earlier file.
        const previous = autoTopic.current;
        const topic = topicFromFile(file.name);
        autoTopic.current = topic;
        setSubject((current) => (!current || current === previous ? topic : current));
      } else {
        setError("Could not extract text from this file.");
      }
    } catch {
      setError("File extraction failed. Try pasting the text instead.");
    } finally {
      setIsExtracting(false);
    }
  }

  async function handleCreate(e) {
    e.preventDefault();
    if (!subject.trim()) { setError("Topic is required."); return; }
    setError("");
    setLoading(true);
    setLoadingMsg("Generating questions — this may take 30–60 seconds.");
    try {
      const body = {
        subject,
        difficulty,
        num_questions: numQuestions,
        time_per_question: timePerQuestion,
        ...(studyText.trim().length >= 50 ? { study_text: studyText } : {}),
      };
      const res = await fetch(`${DJANGO_API_URL}/clash/create/`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Token ${token}` },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) { setError(data.detail || "Failed to create room."); setLoading(false); return; }
      navigate(`/clash/lobby/${data.room_code}`, { state: data });
    } catch {
      setError("Network error. Please try again.");
      setLoading(false);
    }
  }

  async function handleJoin(e) {
    e.preventDefault();
    const code = joinCode.trim().toUpperCase();
    if (!code) { setError("Enter a room code."); return; }
    setError("");
    setLoading(true);
    setLoadingMsg("Joining room…");
    try {
      const res = await fetch(`${DJANGO_API_URL}/clash/join/`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Token ${token}` },
        body: JSON.stringify({ room_code: code }),
      });
      const data = await res.json();
      if (!res.ok) { setError(data.detail || "Failed to join room."); setLoading(false); return; }
      navigate(`/clash/lobby/${data.room_code}`, { state: data });
    } catch {
      setError("Network error. Please try again.");
      setLoading(false);
    }
  }

  return (
    <AppShell>
      <div className="clash-create-page">
        {(loading || isExtracting) && (
          <Working message={isExtracting ? "Extracting text from file…" : loadingMsg} />
        )}

        {/* ── Hero ── */}
        <div className="clash-hero">
          <div className="clash-hero-text">
            <h1 className="clash-hero-heading">Clash</h1>
            <p className="clash-hero-tagline">Real-time multiplayer quiz battles</p>
            <div className="clash-hero-stats">
              <div className="clash-hero-stat">
                <span className="clash-hero-stat-num">20</span>
                <span className="clash-hero-stat-label">Max Players</span>
              </div>
              <div className="clash-hero-stat">
                <span className="clash-hero-stat-num">1500</span>
                <span className="clash-hero-stat-label">Max pts / Q</span>
              </div>
              <div className="clash-hero-stat">
                <span className="clash-hero-stat-num">Live</span>
                <span className="clash-hero-stat-label">Leaderboard</span>
              </div>
            </div>
            <button
              className="clash-hero-history-btn"
              type="button"
              onClick={() => navigate("/clash/history")}
            >
              My History →
            </button>
          </div>
          <div className="clash-hero-visual">
            <div className="clash-hero-player">
              <div className="clash-hero-circle"><FontAwesomeIcon icon={faUser} /></div>
              <span className="clash-hero-player-label">Host</span>
            </div>
            <div className="clash-hero-vs-badge">VS</div>
            <div className="clash-hero-player">
              <div className="clash-hero-circle"><FontAwesomeIcon icon={faUsers} /></div>
              <span className="clash-hero-player-label">Players</span>
            </div>
          </div>
        </div>

        <Segmented label="Host or join" value={tab} onChange={(next) => { setTab(next); setError(""); }}
          options={[["host", "Host a room"], ["join", "Join a room"]]} />

        {error && <div className="st-alert" role="alert">{error}</div>}

        {tab === "host" ? (
          <form onSubmit={handleCreate} noValidate>
            <section className="st-card">
              <h2>Study material (optional)</h2>
              <Segmented label="Material source" value={sourceTab} onChange={setSourceTab} options={[
                ["file", "File", faCloudUploadAlt],
                ["text", "Text", faKeyboard],
              ]} />
              {sourceTab === "file" ? (
                <div>
                  <DropZone inputRef={fileInputRef} accept=".pdf,.docx,.ppt,.pptx,.txt" onFile={extractFile}
                    busy={isExtracting} hint="PDF, DOCX, PPT, PPTX or TXT"
                    fileName={fileName && studyText
                      ? `${fileName}, ${studyText.length.toLocaleString()} characters read`
                      : fileName} />
                </div>
              ) : (
                <div>
                  <textarea className="st-input is-tall" aria-label="Study text" value={studyText}
                    placeholder="Paste your notes here…" disabled={loading}
                    onChange={(e) => { setStudyText(e.target.value); setError(""); }} />
                  <div className="st-muted">{studyText.length.toLocaleString()} / 50,000 characters</div>
                </div>
              )}
            </section>

            <section className="st-card">
              <h2>Your clash</h2>
              <label className="st-field">
                <span>Topic</span>
                <input className="st-input" value={subject} disabled={loading}
                  onChange={(e) => { setSubject(e.target.value); setError(""); }}
                  placeholder="e.g. Cell biology, World War II, Python…" />
              </label>
              <div className="st-field">
                <span>Difficulty</span>
                <Segmented label="Difficulty" value={difficulty} onChange={setDifficulty}
                  options={[["easy", "Easy"], ["medium", "Medium"], ["hard", "Hard"]]} />
              </div>
              <div className="st-field">
                <span>Questions</span>
                <Segmented label="Questions" value={numQuestions} onChange={setNumQuestions}
                  options={[5, 10, 15, 20, 25, 30].map((n) => [n, n])} />
              </div>
              <div className="st-field">
                <span>Time per question</span>
                <Segmented label="Time per question" value={timePerQuestion} onChange={setTimePerQuestion}
                  options={[10, 15, 20, 30].map((n) => [n, `${n}s`])} />
              </div>
            </section>

            <button className="st-btn is-primary is-big" type="submit" disabled={loading || isExtracting}>
              Create room
            </button>
          </form>
        ) : (
          <form className="st-card" onSubmit={handleJoin}>
            <h2>Enter the room code</h2>
            <p className="st-muted">The host shares a 6-character code.</p>
            <div className="clash-join-code-wrap">
              <input
                className="clash-code-input"
                aria-label="Room code"
                value={joinCode}
                onChange={e => { setJoinCode(e.target.value.toUpperCase()); setError(""); }}
                placeholder="XXXXXX"
                maxLength={6}
                disabled={loading}
                autoComplete="off"
                spellCheck={false}
              />
            </div>
            <button className="st-btn is-primary is-big" type="submit" disabled={loading || joinCode.length < 6}>
              Join room
            </button>
          </form>
        )}
      </div>
    </AppShell>
  );
}
