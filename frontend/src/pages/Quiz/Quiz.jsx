import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import Navbar from '../../components/Navbar';
import RichTextRenderer from '../../utils/richTextRenderer';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faArrowLeft, faArrowRight, faClock, faFlag } from '@fortawesome/free-solid-svg-icons';
import './Quiz.css';
import djangoApi, { AI_REQUEST, DJANGO_HEALTH_ENDPOINT } from '../../services/api';

const pingServers = () => {
    fetch(DJANGO_HEALTH_ENDPOINT).catch(() => {});
};

const Quiz = () => {
    const location = useLocation();
    const navigate = useNavigate();
    const { isAuthenticated, isLoading } = useAuth();

    const { quizData } = location.state || { quizData: null };
    const REDIRECT_PATH = '/quiz/create';

    const [currentIndex, setCurrentIndex] = useState(0);
    const [userAnswers, setUserAnswers] = useState({});
    const [flaggedQuestions, setFlaggedQuestions] = useState({});
    const [timeRemaining, setTimeRemaining] = useState(0);
    const [timerInitialized, setTimerInitialized] = useState(false);
    const [isTimeHidden, setIsTimeHidden] = useState(false);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [submitError, setSubmitError] = useState(null);
    const [timeUpBanner, setTimeUpBanner] = useState(false);

    const allQuestions = quizData
        ? [...(quizData.mcq_questions || []), ...(quizData.short_questions || [])]
        : [];

    const storageKey = `lamla_quiz_${quizData?.id || 'temp'}`;
    const autoSubmittedRef = useRef(false);
    const initializedRef = useRef(false);

    const submitQuiz = useCallback(async () => {
        if (isSubmitting) return;
        setIsSubmitting(true);
        try {
            const response = await djangoApi.post('/quiz/submit/', {
                quiz_id: quizData.id,
                quiz_data: quizData,
                user_answers: userAnswers,
                total_questions: allQuestions.length,
                practice: Boolean(quizData.practice),
            }, AI_REQUEST);
            localStorage.removeItem(storageKey);
            navigate('/quiz/results', { state: { results: response.data } });
        } catch (err) {
            console.error('Submission failed', err);
            setIsSubmitting(false);
            setSubmitError(err.response?.data?.error || 'Failed to submit quiz. Please check your connection.');
        }
    }, [isSubmitting, quizData, userAnswers, allQuestions.length, storageKey, navigate]);

    useEffect(() => {
        if (!isLoading && !isAuthenticated) navigate('/auth/login');
    }, [isLoading, isAuthenticated, navigate]);

    useEffect(() => {
        if (initializedRef.current) return;

        if (!quizData) {
            navigate(REDIRECT_PATH);
            return;
        }

        initializedRef.current = true;

        const saved = localStorage.getItem(storageKey);
        if (saved) {
            const parsed = JSON.parse(saved);
            setUserAnswers(parsed.userAnswers || {});
            setFlaggedQuestions(parsed.flaggedQuestions || {});
            setCurrentIndex(parsed.currentIndex || 0);
            const remaining = Math.max(0, Math.floor((parsed.endTime - Date.now()) / 1000));
            setTimeRemaining(remaining);
            setTimerInitialized(true);
        } else {
            const timeLimitMinutes = parseInt(quizData.time_limit, 10);
            if (isNaN(timeLimitMinutes) || timeLimitMinutes <= 0) {
                setTimeRemaining(10 * 60);
            } else {
                setTimeRemaining(timeLimitMinutes * 60);
            }
            setTimerInitialized(true);
        }
    }, [quizData, navigate, storageKey]);

    useEffect(() => {
        if (!timerInitialized || timeRemaining === undefined) {
            return;
        }

        const timer = setInterval(() => {
            setTimeRemaining((prev) => Math.max(0, prev - 1));
        }, 1000);

        return () => clearInterval(timer);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [timerInitialized]);

    useEffect(() => {
        if (timerInitialized && timeRemaining <= 0 && !autoSubmittedRef.current && !isSubmitting) {
            autoSubmittedRef.current = true;
            setTimeUpBanner(true);
            submitQuiz();
        }
    }, [timeRemaining, timerInitialized, isSubmitting, submitQuiz]);

    useEffect(() => {
        if (quizData && timerInitialized && timeRemaining > 0) {
            const state = {
                userAnswers,
                flaggedQuestions,
                currentIndex,
                endTime: Date.now() + timeRemaining * 1000,
            };
            localStorage.setItem(storageKey, JSON.stringify(state));
        }
    }, [userAnswers, flaggedQuestions, currentIndex, timeRemaining, storageKey, quizData, timerInitialized]);

    const handleAnswer = (val) => {
        setUserAnswers((prev) => ({ ...prev, [currentIndex]: val }));
    };

    const toggleFlag = () => {
        setFlaggedQuestions((prev) => ({ ...prev, [currentIndex]: !prev[currentIndex] }));
    };

    const formatTime = (seconds) => {
        const h = Math.floor(seconds / 3600);
        const m = Math.floor((seconds % 3600) / 60);
        const s = seconds % 60;
        return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    };

    if (!quizData || allQuestions.length === 0) {
        return null;
    }

    if (!timerInitialized) {
        return (
            <>
                <Navbar brandOnly />
                <div className="quiz-page"><p className="quiz-state-text">Loading quiz...</p></div>
            </>
        );
    }

    if (timeRemaining === undefined || timeRemaining === null || isNaN(timeRemaining)) {
        return (
            <>
                <Navbar brandOnly />
                <div className="quiz-page"><p className="quiz-state-text">Error: Timer initialization failed. Please refresh the page.</p></div>
            </>
        );
    }

    const currentQ = allQuestions[currentIndex];
    const hasOptions = Array.isArray(currentQ.options) && currentQ.options.length > 0;
    const flagged = !!flaggedQuestions[currentIndex];
    const answered = allQuestions.filter((_, i) => userAnswers[i]?.trim()).length;
    const isLast = currentIndex === allQuestions.length - 1;
    const timerTone = timeRemaining <= 60 ? 'is-danger' : timeRemaining <= 300 ? 'is-warn' : '';

    return (
        <>
            <Navbar brandOnly />
            <main className="quiz-page" onClick={pingServers}>
                <section className="quiz-card quiz-head">
                    <div className="quiz-head-row">
                        <div>
                            <h1>{quizData.subject || 'Quiz'}</h1>
                            <p>{answered} of {allQuestions.length} answered</p>
                        </div>
                        <button type="button" className={`quiz-timer ${timerTone}`}
                            onClick={() => setIsTimeHidden(!isTimeHidden)}
                            aria-label={isTimeHidden ? 'Show the time left' : 'Hide the time left'}>
                            <FontAwesomeIcon icon={faClock} />
                            <span>{isTimeHidden ? 'Show time' : formatTime(timeRemaining)}</span>
                        </button>
                    </div>

                    <nav className="quiz-steps" aria-label="Questions">
                        {allQuestions.map((_, i) => (
                            <button
                                key={i}
                                type="button"
                                aria-current={currentIndex === i ? 'step' : undefined}
                                aria-label={`Question ${i + 1}${userAnswers[i] ? ', answered' : ''}${flaggedQuestions[i] ? ', flagged' : ''}`}
                                className={[
                                    userAnswers[i] ? 'is-answered' : '',
                                    flaggedQuestions[i] ? 'is-flagged' : '',
                                ].join(' ').trim()}
                                onClick={() => setCurrentIndex(i)}
                            >
                                {i + 1}
                            </button>
                        ))}
                    </nav>
                </section>

                <section className="quiz-card">
                    <header className="quiz-question-head">
                        <span>Question {currentIndex + 1} of {allQuestions.length}</span>
                        <button type="button" className={flagged ? 'is-on' : ''} aria-pressed={flagged} onClick={toggleFlag}>
                            <FontAwesomeIcon icon={faFlag} /> {flagged ? 'Flagged' : 'Flag'}
                        </button>
                    </header>

                    <RichTextRenderer text={currentQ.question} className="quiz-question-text" />

                    {hasOptions ? (
                        <div className="quiz-options" role="radiogroup" aria-label="Answer choices">
                            {currentQ.options.map((opt, idx) => {
                                const letter = String.fromCharCode(65 + idx);
                                const checked = userAnswers[currentIndex] === letter;
                                return (
                                    <button
                                        key={idx}
                                        type="button"
                                        role="radio"
                                        aria-checked={checked}
                                        className="quiz-option"
                                        onClick={() => handleAnswer(letter)}
                                    >
                                        <i>{letter}</i>
                                        <RichTextRenderer text={opt} />
                                    </button>
                                );
                            })}
                        </div>
                    ) : (
                        <textarea
                            className="quiz-written"
                            rows={4}
                            aria-label="Your answer"
                            placeholder="Type your answer"
                            value={userAnswers[currentIndex] || ''}
                            onChange={(e) => handleAnswer(e.target.value)}
                        />
                    )}
                </section>

                <div className="quiz-actions">
                    <button type="button" className="quiz-btn" disabled={currentIndex === 0}
                        onClick={() => setCurrentIndex((prev) => prev - 1)}>
                        <FontAwesomeIcon icon={faArrowLeft} /> Previous
                    </button>

                    {isLast ? (
                        <button type="button" className="quiz-btn is-primary" onClick={submitQuiz} disabled={isSubmitting}>
                            {isSubmitting ? 'Submitting…' : 'Finish and submit'}
                        </button>
                    ) : (
                        <button type="button" className="quiz-btn is-primary"
                            onClick={() => setCurrentIndex((prev) => prev + 1)}>
                            Next <FontAwesomeIcon icon={faArrowRight} />
                        </button>
                    )}
                </div>

                {timeUpBanner && <div className="quiz-banner">Time's up! Submitting your answers…</div>}
                {submitError && <div className="quiz-banner is-error" role="alert">{submitError}</div>}
            </main>
        </>
    );
};

export default Quiz;
