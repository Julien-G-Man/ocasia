import { useState, useEffect } from "react";
import { useNavigate, useParams, useLocation } from "react-router-dom";
import Navbar from "../../components/Navbar";
import "./Clash.css";
import { AnswerReview, Leaderboard, MyResult, Podium } from "./shared";

const DJANGO_API_URL = import.meta.env.VITE_DJANGO_API_URL;

export default function ClashResults() {
  const { code } = useParams();
  const location = useLocation();
  const navigate = useNavigate();

  const token = localStorage.getItem("auth_token");
  const userRaw = localStorage.getItem("user");
  const currentUser = userRaw ? JSON.parse(userRaw) : null;

  const [rankings, setRankings] = useState(location.state?.rankings ?? []);
  const [room, setRoom] = useState(null);
  const [questions, setQuestions] = useState([]);
  const [myAnswers, setMyAnswers] = useState([]);
  const [loading, setLoading] = useState(!location.state?.rankings?.length);
  const [error, setError] = useState("");
  const [showReview, setShowReview] = useState(false);

  useEffect(() => {
    if (!token) { navigate("/auth/login"); return; }
    fetch(`${DJANGO_API_URL}/clash/${code}/results/`, {
      headers: { Authorization: `Token ${token}` },
    })
      .then(r => r.json())
      .then(data => {
        if (data.detail) { setError(data.detail); setLoading(false); return; }
        setRankings(data.rankings?.length ? data.rankings : rankings);
        setRoom(data);
        setQuestions(data.questions || []);
        setMyAnswers(data.my_answers || []);
        setLoading(false);
      })
      .catch(() => {
        if (rankings.length) setLoading(false);
        else { setError("Failed to load results."); setLoading(false); }
      });
  }, []); // eslint-disable-line

  if (loading) {
    return (
      <>
        <Navbar />
        <div className="clash-results-page clash-center-screen">
          <div className="clash-spinner" />
          <p>Loading results…</p>
        </div>
      </>
    );
  }

  if (error) {
    return (
      <>
        <Navbar />
        <div className="clash-results-page">
          <p className="clash-error">{error}</p>
          <button className="clash-btn-primary" onClick={() => navigate("/clash")}>
            Back to Clash
          </button>
        </div>
      </>
    );
  }

  const myEntry = rankings.find(r => r.username === currentUser?.username);

  return (
    <>
    <Navbar />
    <div className="clash-results-page">
      <p className="clash-kicker">Final Results</p>
      <h1 className="clash-page-title">Game Over</h1>
      <p className="clash-page-sub">
        Room {code}{room?.subject ? ` · ${room.subject}` : ""}{room?.num_questions ? ` · ${room.num_questions} questions` : ""}
      </p>

      {myEntry && <MyResult entry={myEntry} numQuestions={room?.num_questions} />}
      <Podium rankings={rankings} />
      <Leaderboard rankings={rankings} myUsername={currentUser?.username} numQuestions={room?.num_questions} />

      {/* ── Answer review toggle ── */}
      {questions.length > 0 && (
        <button
          className="clash-btn-secondary"
          style={{ marginBottom: "8px" }}
          onClick={() => setShowReview(v => !v)}
        >
          {showReview ? "Hide Answer Review" : "Review Answers"}
        </button>
      )}
      {showReview && <AnswerReview questions={questions} myAnswers={myAnswers} />}

      {/* ── Actions ── */}
      <div className="clash-results-actions">
        <button className="clash-btn-secondary" onClick={() => navigate("/clash/history")}>
          My History
        </button>
        <button className="clash-btn-secondary" onClick={() => navigate("/clash")}>
          New Clash
        </button>
        <button className="clash-btn-primary" onClick={() => navigate("/dashboard")}>
          Dashboard
        </button>
      </div>
    </div>
    </>
  );
}
