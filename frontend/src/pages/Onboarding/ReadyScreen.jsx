import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faArrowRight, faBookOpen, faCheck, faWandMagicSparkles } from '@fortawesome/free-solid-svg-icons';
import djangoApi, { AI_REQUEST, getApiErrorMessage } from '../../services/api';

const FEATURES = [
    { to: '/quiz/create', image: 'card-quiz.jpg', title: 'Quiz', text: 'From your notes, slides or a video' },
    { to: '/flashcards/create', image: 'card-flashcards.jpg', title: 'Flashcards', text: 'Remember more with spaced repetition' },
    { to: '/clash', image: 'card-clash.jpg', title: 'Clash', text: 'Challenge your friends live' },
];

// Long enough to read "ready" before the timer starts.
const READY_PAUSE_MS = 1500;

/** The last onboarding screen: ask Socrates for a quiz, or go somewhere else. */
const ReadyScreen = ({ username, onDashboard }) => {
    const navigate = useNavigate();
    const [prompt, setPrompt] = useState('Surprise me');
    const [count, setCount] = useState(10);
    const [minutes, setMinutes] = useState(10);
    const [status, setStatus] = useState('idle'); // idle, writing or ready
    const [quiz, setQuiz] = useState(null);
    const [error, setError] = useState('');
    // A quiz that arrives after the student has left must not pull them back.
    const here = useRef(true);

    useEffect(() => {
        here.current = true;
        return () => { here.current = false; };
    }, []);

    useEffect(() => {
        if (status !== 'ready') return undefined;
        const timer = setTimeout(() => navigate('/quiz/play', { state: { quizData: quiz } }), READY_PAUSE_MS);
        return () => clearTimeout(timer);
    }, [status, quiz, navigate]);

    const generate = async (e) => {
        e.preventDefault();
        setError('');
        setStatus('writing');
        try {
            const { data } = await djangoApi.post('/quiz/quick/',
                { prompt: prompt.trim(), num_questions: count, quiz_time: minutes }, AI_REQUEST);
            if (!here.current) return;
            setQuiz(data);
            setStatus('ready');
        } catch (err) {
            if (!here.current) return;
            setError(getApiErrorMessage(err, 'Could not write your quiz. Please try again.'));
            setStatus('idle');
        }
    };

    if (status !== 'idle') {
        const ready = status === 'ready';
        return (
            <section className="ob-body" key="wait" aria-live="polite">
                <div className={`ob-badge ${ready ? '' : 'is-busy'}`}>
                    <FontAwesomeIcon icon={ready ? faCheck : faWandMagicSparkles} />
                </div>
                <h1>{ready ? 'Your quiz is ready' : 'Socrates is writing your quiz'}</h1>
                <p className="ob-lead">
                    {ready
                        ? `${quiz.subject} · ${minutes} minutes. Starting now.`
                        : `${count} questions. This can take up to a minute.`}
                </p>
            </section>
        );
    }

    return (
        <section className="ob-body" key="done">
            <h1>You're all set, {username}</h1>
            <p className="ob-lead">Tell Socrates what to quiz you on, or let it surprise you.</p>
            <form className="ob-ask" onSubmit={generate}>
                <textarea value={prompt} rows={3} maxLength={500} aria-label="Tell Socrates what to quiz you on"
                    placeholder="Quiz me on…" onChange={(e) => setPrompt(e.target.value)}
                    onFocus={(e) => e.target.select()} />
                <div className="ob-ask-actions">
                    <select value={count} aria-label="Number of questions" onChange={(e) => setCount(Number(e.target.value))}>
                        {[5, 10, 20].map((n) => <option key={n} value={n}>{n} questions</option>)}
                    </select>
                    <select value={minutes} aria-label="Time limit" onChange={(e) => setMinutes(Number(e.target.value))}>
                        {[5, 10, 20].map((n) => <option key={n} value={n}>{n} min</option>)}
                    </select>
                    <button type="submit" className="ob-primary">
                        <FontAwesomeIcon icon={faWandMagicSparkles} /> Generate quiz
                    </button>
                </div>
            </form>
            {error && <p className="ob-error" role="alert">{error}</p>}

            <div className="ob-features">
                <h2>More ways to study</h2>
                <div className="ob-feature-grid">
                    {FEATURES.map(({ to, image, title, text }) => (
                        <Link key={to} to={to} className="ob-feature"
                            style={{ backgroundImage: `linear-gradient(180deg, rgba(0,0,0,0.25), rgba(0,0,0,0.82)), url('/assets/${image}')` }}>
                            <strong>{title}</strong>
                            <span>{text}</span>
                        </Link>
                    ))}
                </div>
            </div>

            <div className="ob-exits">
                <Link to="/materials/community" className="ob-secondary">
                    <FontAwesomeIcon icon={faBookOpen} /> Browse Library
                </Link>
                <button type="button" className="ob-primary" onClick={onDashboard}>
                    Go to Dashboard <FontAwesomeIcon icon={faArrowRight} />
                </button>
            </div>
        </section>
    );
};

export default ReadyScreen;
