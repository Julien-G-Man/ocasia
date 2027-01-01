import React, { useEffect, useState } from 'react';
import { useLocation, useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import Navbar from '../../components/Navbar';
import Footer from '../../components/Footer';
import RichTextRenderer from '../../utils/richTextRenderer';
import './QuizResults.css';
import djangoApi from '../../services/api';
import { dashboardService } from '../../services/dashboard';

const downloadAsText = (results) => {
    const { score, total, score_percent, details, subject, difficulty } = results;
    const timestamp = new Date().toLocaleString();

    let content = 'QUIZ RESULTS REPORT\n';
    content += `${'='.repeat(60)}\n\n`;
    content += `Subject: ${subject}\n`;
    content += `Difficulty: ${difficulty}\n`;
    content += `Date: ${timestamp}\n`;
    content += `Score: ${score}/${total} (${score_percent.toFixed(1)}%)\n`;
    content += `${'='.repeat(60)}\n\n`;
    content += 'DETAILED ANSWER REVIEW\n';
    content += `${'-'.repeat(60)}\n\n`;

    details.forEach((detail, idx) => {
        content += `Q${idx + 1}. ${detail.question}\n`;
        content += `Your Answer: ${detail.user_answer_display || detail.user_answer || '(Unanswered)'}\n`;
        content += `Correct Answer: ${detail.correct_answer_display || detail.correct_answer}\n`;
        content += `Status: ${detail.is_correct === null ? 'NOT GRADED' : detail.is_correct ? 'CORRECT' : 'INCORRECT'}\n`;
        if (detail.reasoning) content += `Evaluation: ${detail.reasoning}\n`;
        if (detail.explanation) content += `Explanation: ${detail.explanation}\n`;
        content += '\n';
    });

    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    const link = document.createElement('a');
    const url = URL.createObjectURL(blob);
    link.setAttribute('href', url);
    link.setAttribute('download', `Quiz_Results_${subject.replace(/\s+/g, '_')}.txt`);
    link.style.display = 'none';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
};

const downloadAsPDF = async (results) => {
    try {
        const response = await djangoApi.post('/quiz/download/', { results, format: 'pdf' }, { responseType: 'blob' });
        const blob = response.data;
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `Quiz_Results_${results.subject.replace(/\s+/g, '_')}.pdf`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
    } catch (err) {
        console.error('PDF download failed:', err);
        alert('Failed to download PDF. Please try TXT or DOCX format.');
    }
};

const downloadAsDOCX = async (results) => {
    try {
        const response = await djangoApi.post('/quiz/download/', { results, format: 'docx' }, { responseType: 'blob' });
        const blob = response.data;
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `Quiz_Results_${results.subject.replace(/\s+/g, '_')}.docx`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
    } catch (err) {
        console.error('DOCX download failed:', err);
        alert('Failed to download DOCX. Please try TXT or PDF format.');
    }
};

const QuizResults = ({ user }) => {
    const location = useLocation();
    const navigate = useNavigate();
    const { isAuthenticated, isLoading } = useAuth();
    const results = location.state?.results;

    const [rating, setRating] = useState(0);
    const [hoverRating, setHoverRating] = useState(0);
    const [feedbackSent, setFeedbackSent] = useState(false);
    const [feedbackMessage, setFeedbackMessage] = useState('');
    const [onlyMissed, setOnlyMissed] = useState(false);

    useEffect(() => {
        if (!isLoading && !isAuthenticated) navigate('/auth/login');
    }, [isLoading, isAuthenticated, navigate]);

    useEffect(() => {
        if (!results) navigate('/quiz/create');
    }, [results, navigate]);

    useEffect(() => {
        let mounted = true;

        const loadFeedback = async () => {
            try {
                const data = await dashboardService.getQuizFeedbackSummary('quiz_results');
                if (!mounted) return;

                if (data?.user_rating) {
                    setRating(Number(data.user_rating));
                    setFeedbackSent(true);
                    setFeedbackMessage('Your rating is saved.');
                }
            } catch (err) {
                console.error('Could not load feedback summary:', err);
            }
        };

        loadFeedback();

        return () => {
            mounted = false;
        };
    }, []);

    if (!results) return null;

    const { score, total, score_percent, details, subject } = results;
    const missed = details.filter((detail) => !detail.is_correct);

    const retryMissed = () => {
        const questions = missed.map((detail) => ({
            question: detail.question,
            type: detail.options?.length ? 'mcq' : 'short',
            options: detail.options || [],
            answer: detail.correct_answer,
            explanation: detail.explanation,
        }));
        const written = questions.filter((q) => q.type === 'short');
        navigate('/quiz/play', {
            state: {
                quizData: {
                    id: `retry-${Date.now()}`,
                    subject,
                    difficulty: results.difficulty,
                    mcq_questions: questions.filter((q) => q.type === 'mcq'),
                    short_questions: written,
                    time_limit: Math.max(2, questions.length + written.length), // minutes
                    practice: true,
                },
            },
        });
    };

    const APP_URL = (import.meta.env.VITE_APP_URL || window.location.origin).replace(/\/$/, "");
    const handleShare = () => {
        const shareData = {
            title: 'Ocasia Quiz',
            text: `I scored ${score}/${total} on the ${subject} quiz!`,
            url: APP_URL,
        };

        if (navigator.share) {
            navigator.share(shareData);
        } else {
            navigator.clipboard.writeText(`${shareData.text} ${shareData.url}`);
            alert('Link copied to clipboard.');
        }
    };

    const submitFeedback = async (val) => {
        try {
            const payload = await dashboardService.submitQuizFeedback({
                rating: val,
                source: 'quiz_results',
            });
            setRating(Number(payload?.rating || val));
            setFeedbackSent(true);
            setFeedbackMessage('Thanks. Your rating was saved.');
        } catch (err) {
            console.error('Failed to save feedback:', err);
            setRating(val);
            setFeedbackSent(true);
            setFeedbackMessage('Saved locally. We could not sync right now.');
        }
    };

    const ungraded = details.filter((detail) => detail.is_correct === null).length;
    const wrong = missed.length - ungraded;
    const headline = score_percent >= 80 ? 'Excellent work' : score_percent >= 50 ? 'Good effort' : 'Time to review';
    const tone = score_percent >= 80 ? 'good' : score_percent >= 50 ? 'fair' : 'low';

    return (
        <>
            <Navbar user={user} />
            <main className="results-page">
                <section className="results-card results-summary">
                    <div className={`results-ring is-${tone}`} style={{ '--score': score_percent }}>
                        <div>
                            <strong>{Math.round(score_percent)}%</strong>
                            <span>{score} of {total}</span>
                        </div>
                    </div>
                    <div className="results-summary-text">
                        <h1>{headline}</h1>
                        <p>{subject}</p>
                        <ul className="results-counts">
                            <li className="is-correct">{score} correct</li>
                            {wrong > 0 && <li className="is-incorrect">{wrong} to review</li>}
                            {ungraded > 0 && <li>{ungraded} not graded</li>}
                        </ul>
                        {results.practice && <p className="results-muted">Practice run: not added to your progress.</p>}
                        <div className="results-buttons">
                            {missed.length > 0 && (
                                <button className="results-btn is-primary" onClick={retryMissed}>
                                    Retry {missed.length} missed
                                </button>
                            )}
                            <Link to="/quiz/create" className={`results-btn ${missed.length ? '' : 'is-primary'}`}>New quiz</Link>
                            <button className="results-btn" onClick={handleShare}>Share</button>
                        </div>
                    </div>
                </section>

                <div className="results-review-head">
                    <h2>Your answers</h2>
                    {missed.length > 0 && missed.length < details.length && (
                        <div className="results-filter">
                            <button aria-pressed={!onlyMissed} onClick={() => setOnlyMissed(false)}>All {details.length}</button>
                            <button aria-pressed={onlyMissed} onClick={() => setOnlyMissed(true)}>To review {missed.length}</button>
                        </div>
                    )}
                </div>

                {details.map((detail, idx) => {
                    if (onlyMissed && detail.is_correct) return null;
                    const picked = (detail.user_answer || '').toUpperCase()[0];
                    const right = (detail.correct_answer || '').toUpperCase()[0];
                    const [state, label] = detail.is_correct ? ['correct', 'Correct']
                        : !detail.user_answer ? ['skipped', 'Skipped']
                        : detail.is_correct === null ? ['skipped', 'Not graded']
                        : ['incorrect', 'Incorrect'];
                    const isMcq = detail.options?.length > 0;

                    return (
                        <article key={idx} className={`results-card results-question is-${state}`}>
                            <header>
                                <span>Question {idx + 1}</span>
                                <b>{label}</b>
                            </header>
                            <RichTextRenderer text={detail.question} className="results-question-text" />

                            {isMcq ? (
                                <ul className="results-options">
                                    {detail.options.map((option, i) => {
                                        const letter = String.fromCharCode(65 + i);
                                        const mark = letter === right ? 'is-right' : letter === picked ? 'is-wrong' : '';
                                        return (
                                            <li key={letter} className={mark}>
                                                <i>{letter}</i>
                                                <RichTextRenderer text={option} />
                                                {mark && (
                                                    <em>{letter !== picked ? 'Correct answer' : 'Your answer'}</em>
                                                )}
                                            </li>
                                        );
                                    })}
                                </ul>
                            ) : (
                                <div className="results-written">
                                    <div className={detail.is_correct ? 'is-right' : detail.is_correct === false && detail.user_answer ? 'is-wrong' : ''}>
                                        <h3>Your answer</h3>
                                        <RichTextRenderer text={detail.user_answer || 'No answer'} />
                                    </div>
                                    <div className="is-right">
                                        <h3>Model answer</h3>
                                        <RichTextRenderer text={detail.correct_answer_display || detail.correct_answer} />
                                    </div>
                                    {detail.reasoning && <RichTextRenderer text={detail.reasoning} className="results-muted" />}
                                </div>
                            )}

                            {detail.explanation && (
                                <div className="results-why">
                                    <h3>Why</h3>
                                    <RichTextRenderer text={detail.explanation} />
                                </div>
                            )}
                        </article>
                    );
                })}

                <section className="results-card results-footer">
                    <div>
                        <h3>Rate this quiz</h3>
                        <div className="results-stars" role="group" aria-label="Rate quiz experience">
                            {[1, 2, 3, 4, 5].map((star) => (
                                <button
                                    key={star}
                                    type="button"
                                    className={(hoverRating || rating) >= star ? 'active' : ''}
                                    aria-label={`Rate ${star} star${star > 1 ? 's' : ''}`}
                                    onMouseEnter={() => !feedbackSent && setHoverRating(star)}
                                    onMouseLeave={() => setHoverRating(0)}
                                    onClick={() => !feedbackSent && submitFeedback(star)}
                                    disabled={feedbackSent}
                                >
                                    ★
                                </button>
                            ))}
                        </div>
                        {feedbackSent && <p className="results-muted">{feedbackMessage || 'Thanks for your feedback!'}</p>}
                    </div>
                    <div>
                        <h3>Download</h3>
                        <div className="results-buttons">
                            <button className="results-btn" onClick={() => downloadAsPDF(results)}>PDF</button>
                            <button className="results-btn" onClick={() => downloadAsDOCX(results)}>DOCX</button>
                            <button className="results-btn" onClick={() => downloadAsText(results)}>TXT</button>
                        </div>
                    </div>
                </section>

                <p className="results-donate">
                    Enjoying Ocasia? Help keep it free for every student. <Link to="/donate">Support Ocasia →</Link>
                </p>
            </main>
            <Footer />
        </>
    );
};

export default QuizResults;
