import { useState, useEffect } from "react";
import { useNavigate, useParams } from "react-router-dom";
import AppShell from "../../components/AppShell/AppShell";
import "./Clash.css";
import { formatDateTime } from "../../utils/format";
import { AnswerReview, Leaderboard, MyResult, Podium } from "./shared";

const DJANGO_API_URL = import.meta.env.VITE_DJANGO_API_URL;

export default function ClashHistoryDetail() {
  const { code } = useParams();
  const navigate = useNavigate();
  const token = localStorage.getItem("auth_token");
  const userRaw = localStorage.getItem("user");
  const currentUser = userRaw ? JSON.parse(userRaw) : null;

  const [room, setRoom] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showReview, setShowReview] = useState(false);

  useEffect(() => {
    if (!token) { navigate("/auth/login"); return; }
    fetch(`${DJANGO_API_URL}/clash/my/${code}/`, {
      headers: { Authorization: `Token ${token}` },
    })
      .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(data => { setRoom(data); setLoading(false); })
      .catch(() => { setError("Failed to load clash details."); setLoading(false); });
  }, []); // eslint-disable-line

  if (loading) {
    return (
      <AppShell>
        <div className="clash-results-page clash-center-screen">
          <div className="clash-spinner" />
          <p>Loading…</p>
        </div>
      </AppShell>
    );
  }

  if (error || !room) {
    return (
      <AppShell>
        <div className="clash-results-page">
          <p className="clash-error">{error || "Room not found."}</p>
          <button className="clash-btn-primary" onClick={() => navigate("/clash/history")}>
            Back to History
          </button>
        </div>
      </AppShell>
    );
  }

  const myEntry = room.participants.find(p => p.username === currentUser?.username);

  return (
    <AppShell>
      <div className="clash-results-page">
        {/* ── Header ── */}
        <button
          className="clash-history-back-btn"
          onClick={() => navigate("/clash/history")}
        >
          ← History
        </button>
        <p className="clash-kicker">Clash · {code}</p>
        <h1 className="clash-page-title">{room.subject}</h1>
        <p className="clash-page-sub">
          {room.difficulty.charAt(0).toUpperCase() + room.difficulty.slice(1)}
          {" · "}{room.num_questions} questions
          {" · "}{room.time_per_question}s per question
          {" · "}{formatDateTime(room.finished_at)}
        </p>

        {myEntry && <MyResult entry={myEntry} numQuestions={room.num_questions} />}
        <Podium rankings={room.participants} />
        <Leaderboard rankings={room.participants} myUsername={currentUser?.username} numQuestions={room.num_questions} />

        {/* ── Answer review toggle ── */}
        {room.questions?.length > 0 && (
          <button
            className="clash-btn-secondary"
            style={{ marginBottom: "8px" }}
            onClick={() => setShowReview(v => !v)}
          >
            {showReview ? "Hide Answer Review" : "Review Answers"}
          </button>
        )}

        {showReview && <AnswerReview questions={room.questions} myAnswers={room.my_answers} />}

        <div className="clash-results-actions">
          <button className="clash-btn-secondary" onClick={() => navigate("/clash/history")}>
            Back to History
          </button>
          <button className="clash-btn-primary" onClick={() => navigate("/clash")}>
            New Clash
          </button>
        </div>
      </div>
    </AppShell>
  );
}
