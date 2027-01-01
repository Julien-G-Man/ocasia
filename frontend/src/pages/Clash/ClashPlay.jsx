import { useState, useEffect, useRef } from "react";
import { useNavigate, useParams, useLocation } from "react-router-dom";
import Navbar from "../../components/Navbar";
import "./Clash.css";

const DJANGO_API_URL = import.meta.env.VITE_DJANGO_API_URL;
const DJANGO_ROOT_URL = DJANGO_API_URL.replace(/\/api\/?$/, "");
const LETTERS = ["A", "B", "C", "D", "E"];

function buildWsUrl(code, token) {
  const proto = DJANGO_ROOT_URL.startsWith("https") ? "wss" : "ws";
  const host = DJANGO_ROOT_URL.replace(/^https?:\/\//, "");
  return `${proto}://${host}/ws/clash/${code}/?token=${token}`;
}

function medalClass(rank) {
  if (rank === 1) return "gold";
  if (rank === 2) return "silver";
  if (rank === 3) return "bronze";
  return "";
}

// phase: 'connecting' | 'countdown' | 'question' | 'answered' | 'reveal'

export default function ClashPlay() {
  const { code } = useParams();
  const location = useLocation();
  const navigate = useNavigate();

  const token = localStorage.getItem("auth_token");
  const userRaw = localStorage.getItem("user");
  const currentUser = userRaw ? JSON.parse(userRaw) : null;
  const myId = currentUser ? String(currentUser.id) : null;

  const [timePerQuestion, setTimePerQuestion] = useState(
    location.state?.timePerQuestion ?? 20
  );

  const [phase, setPhase] = useState("connecting");
  const [countdown, setCountdown] = useState(null);

  const [qIndex, setQIndex] = useState(0);
  const [qTotal, setQTotal] = useState(0);
  const [qText, setQText] = useState("");
  const [qOptions, setQOptions] = useState([]);

  const [timeLimit, setTimeLimit] = useState(20);
  const [timeRemaining, setTimeRemaining] = useState(20);

  const [selectedAnswer, setSelectedAnswer] = useState(null);
  const [feedback, setFeedback] = useState(null);
  const [reveal, setReveal] = useState(null);
  const [nextIn, setNextIn] = useState(0); // seconds until the next question

  // Persistent standings — updated on question_ended, never cleared
  const [standings, setStandings] = useState([]);
  const [myScore, setMyScore] = useState(0);
  const [myRank, setMyRank] = useState(null);

  const [reconnecting, setReconnecting] = useState(false);

  const wsRef = useRef(null);
  const sentRef = useRef(null);      // last answer sent
  const confirmedRef = useRef(null); // last answer the server received
  const timerRef = useRef(null);
  const phaseRef = useRef("connecting");

  function startTimer(totalSecs, remainingSecs) {
    clearInterval(timerRef.current);
    setTimeLimit(totalSecs);
    setTimeRemaining(remainingSecs);
    const start = Date.now();
    const startRemaining = remainingSecs;
    timerRef.current = setInterval(() => {
      const elapsed = (Date.now() - start) / 1000;
      const left = Math.max(0, startRemaining - elapsed);
      setTimeRemaining(left);
      if (left <= 0) clearInterval(timerRef.current);
    }, 100);
  }

  useEffect(() => {
    if (nextIn <= 0) return;
    const id = setTimeout(() => setNextIn((s) => s - 1), 1000);
    return () => clearTimeout(id);
  }, [nextIn]);

  // Fetch room meta if not passed via nav state
  useEffect(() => {
    if (!token) { navigate("/auth/login"); return; }
    if (location.state?.timePerQuestion) return;
    fetch(`${DJANGO_API_URL}/clash/${code}/`, {
      headers: { Authorization: `Token ${token}` },
    })
      .then(r => r.json())
      .then(data => { if (data.time_per_question) setTimePerQuestion(data.time_per_question); })
      .catch(() => {});
  }, []); // eslint-disable-line

  // WebSocket
  useEffect(() => {
    if (!token) return;
    let ws;
    let retryTimer;
    let attempts = 0;
    let stopped = false;

    // A dropped socket does not say why, so ask the room before trying again:
    // the game may have ended while we were away.
    async function reconnect() {
      try {
        const res = await fetch(`${DJANGO_API_URL}/clash/${code}/`, {
          headers: { Authorization: `Token ${token}` },
        });
        const data = await res.json();
        if (stopped) return;
        if (res.status === 404) return navigate("/clash");
        if (data.status === "finished") return navigate(`/clash/results/${code}`);
        if (data.status === "waiting") return navigate(`/clash/lobby/${code}`);
      } catch {
        // still offline
      }
      if (!stopped) connect();
    }

    function connect() {
      ws = new WebSocket(buildWsUrl(code, token));
      wsRef.current = ws;

      ws.onopen = () => { attempts = 0; setReconnecting(false); };

      ws.onclose = () => {
        if (stopped) return;
        setReconnecting(true);
        retryTimer = setTimeout(reconnect, Math.min(1000 * 2 ** attempts++, 8000));
      };

      ws.onmessage = (ev) => {
        let msg;
        try { msg = JSON.parse(ev.data); } catch { return; }

        switch (msg.type) {

          case "clash.game_starting": {
            let rem = msg.countdown ?? 3;
            setPhase("countdown"); phaseRef.current = "countdown";
            setCountdown(rem);
            const iv = setInterval(() => {
              rem -= 1;
              setCountdown(rem);
              if (rem <= 0) {
                clearInterval(iv);
                setPhase("connecting"); phaseRef.current = "connecting";
              }
            }, 1000);
            break;
          }

          case "clash.new_question":
          case "game_catchup": {
            clearInterval(timerRef.current);
            setQIndex(msg.index);
            setQTotal(msg.total);
            setQText(msg.question);
            setQOptions(msg.options || []);
            const given = msg.type === "game_catchup" && confirmedRef.current?.index === msg.index
              ? confirmedRef.current.answer
              : null;
            const closed = msg.type === "game_catchup" && (msg.open === false || msg.time_remaining <= 0);
            const next = given || closed ? "answered" : "question";
            setSelectedAnswer(given);
            setFeedback(null);
            setReveal(null);
            setNextIn(0);
            setPhase(next); phaseRef.current = next;

            if (msg.type === "game_catchup") {
              const tpq = msg.time_limit ?? timePerQuestion;
              startTimer(tpq, msg.time_remaining);
            } else {
              const serverElapsed = msg.server_time
                ? Math.max(0, Date.now() / 1000 - msg.server_time)
                : 0;
              const tpq = msg.time_limit ?? timePerQuestion;
              startTimer(tpq, Math.max(0, tpq - serverElapsed));
            }
            break;
          }

          case "answer_confirmed": {
            // Receipt only. The result arrives with the reveal.
            confirmedRef.current = sentRef.current;
            setPhase("answered"); phaseRef.current = "answered";
            break;
          }

          case "clash.question_ended": {
            // The clock keeps running; the next question starts when it reaches zero.
            setNextIn(Math.ceil(msg.next_in ?? 0));
            setReveal(msg);
            setStandings(msg.top3 || []);

            const mine = msg.results?.[myId];
            const total = msg.your_scores?.[myId] ?? 0;
            if (mine) {
              setFeedback({ ...mine, total_score: total });
              setMyScore(total);
            }
            setPhase("reveal"); phaseRef.current = "reveal";

            if (myId && msg.your_scores) {
              const sorted = Object.entries(msg.your_scores).sort(([, a], [, b]) => b - a);
              const idx = sorted.findIndex(([uid]) => uid === myId);
              if (idx >= 0) setMyRank(idx + 1);
            }
            break;
          }

          case "clash.game_finished": {
            clearInterval(timerRef.current);
            navigate(`/clash/results/${code}`, { state: { rankings: msg.rankings } });
            break;
          }

          default: break;
        }
      };
    }

    connect();

    return () => {
      stopped = true;
      clearTimeout(retryTimer);
      clearInterval(timerRef.current);
      ws.close();
    };
  }, [token, code]); // eslint-disable-line

  function submitAnswer(answer) {
    if (phaseRef.current !== "question") return;
    if (wsRef.current?.readyState !== WebSocket.OPEN) return;
    sentRef.current = { index: qIndex, answer };
    setSelectedAnswer(answer);
    setPhase("answered"); phaseRef.current = "answered";
    wsRef.current.send(JSON.stringify({ type: "submit_answer", question_index: qIndex, answer }));
  }

  const timerPct = timeLimit > 0 ? Math.min(100, (timeRemaining / timeLimit) * 100) : 0;
  const timerClass = timerPct <= 15 ? "danger" : timerPct <= 33 ? "warning" : "";
  const timerSecs = Math.ceil(timeRemaining);
  const correctAns = reveal?.correct_answer;
  const showReveal = phase === "reveal";
  const myOutsideTop3 = myRank && myRank > 3;

  // ── Connecting ──
  if (phase === "connecting") {
    return (
      <>
        <Navbar />
        <div className="clash-play-page clash-center-screen">
          <div className="clash-spinner" />
          <p>{reconnecting ? "Connection lost. Reconnecting…" : "Connecting to room…"}</p>
        </div>
      </>
    );
  }

  // ── Countdown ──
  if (phase === "countdown") {
    return (
      <>
        <Navbar />
        <div className="clash-play-page clash-center-screen">
          <div className="clash-countdown-num">{countdown}</div>
          <p className="clash-countdown-label">Get ready</p>
        </div>
      </>
    );
  }

  // ── Active game ──
  return (
    <>
    <Navbar />
    <div className="clash-play-page">

      {reconnecting && (
        <div className="clash-reconnect" role="status">Connection lost. Reconnecting…</div>
      )}

      {/* Timer */}
      <div className="clash-timer-row">
        <div className="clash-timer-bar-wrap">
          <div className={`clash-timer-bar-fill ${timerClass}`} style={{ width: `${timerPct}%` }} />
        </div>
        <span className={`clash-timer-num ${timerClass}`}>{timerSecs}s</span>
      </div>
      <p className="clash-progress-label">Question {qIndex + 1} of {qTotal}</p>

      {/* 2-column layout: main + sidebar */}
      <div className="clash-play-layout">

        {/* ── Main column ── */}
        <div className="clash-play-main">

          <div className="clash-question-card">
            <p className="clash-question-text">{qText}</p>
          </div>

          <div className="clash-options-grid">
            {qOptions.map((opt, i) => {
              const letter = LETTERS[i];
              let cls = "clash-option-btn";
              if (showReveal && correctAns) {
                if (letter === correctAns)            cls += " correct";
                else if (letter === selectedAnswer)   cls += " incorrect";
              } else if (letter === selectedAnswer) {
                cls += " selected";
              }
              return (
                <button
                  key={i}
                  className={cls}
                  disabled={phase !== "question" || reconnecting}
                  onClick={() => submitAnswer(letter)}
                >
                  <span className="clash-option-letter">{letter}</span>
                  {opt}
                </button>
              );
            })}
          </div>

          {/* Answer feedback */}
          {feedback && (
            <div className={`clash-answer-feedback ${feedback.correct ? "correct" : "incorrect"}`}>
              <span className="clash-feedback-verdict">
                {feedback.correct ? "Correct" : "Incorrect"}
              </span>
              <span className="clash-feedback-score">
                {feedback.correct ? `+${feedback.points} pts` : "No points"}
                {" · "}Total: {feedback.total_score}
              </span>
            </div>
          )}

          {/* Explanation */}
          {phase === "reveal" && reveal?.explanation && (
            <div className="clash-explanation">
              <strong>Explanation: </strong>{reveal.explanation}
            </div>
          )}

          {phase === "reveal" && nextIn > 0 && (
            <p className="clash-next-in">
              {qIndex + 1 < qTotal ? "Next question" : "Results"} in {nextIn}s
            </p>
          )}

          {/* Waiting */}
          {phase === "answered" && !reveal && (
            <p className="clash-waiting-answers">Waiting for other players…</p>
          )}
        </div>

        {/* ── Sidebar: standings ── */}
        <div className="clash-play-sidebar">
          <div className="clash-mini-leaderboard">
            <p className="clash-mini-leaderboard-title">Standings</p>

            {standings.length === 0 && (
              <p className="clash-mini-empty">Scores appear after each round</p>
            )}

            {standings.map(entry => (
              <div key={entry.user_id} className="clash-mini-row">
                <div className={`clash-rank-badge ${medalClass(entry.rank)}`}>{entry.rank}</div>
                <span className="clash-mini-name">{entry.display_name}</span>
                {entry.user_id === myId && <span className="clash-mini-you-tag">you</span>}
                <span className="clash-mini-score">{entry.score}</span>
              </div>
            ))}

            {/* My row if outside top 3 */}
            {myOutsideTop3 && standings.length > 0 && (
              <>
                <div className="clash-mini-row-divider" />
                <div className="clash-mini-row">
                  <div className="clash-rank-badge">{myRank}</div>
                  <span className="clash-mini-name">You</span>
                  <span className="clash-mini-you-tag">you</span>
                  <span className="clash-mini-score">{myScore}</span>
                </div>
              </>
            )}
          </div>
        </div>

      </div>
    </div>
    </>
  );
}
