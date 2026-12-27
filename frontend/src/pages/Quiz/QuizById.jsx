import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import Navbar from '../../components/Navbar';
import './Quiz.css';
import djangoApi, { getApiErrorMessage } from '../../services/api';

// Opens a stored quiz from its link, then hands it to the quiz player.
const QuizById = () => {
    const { quizId } = useParams();
    const navigate = useNavigate();
    const [message, setMessage] = useState('Loading quiz...');

    useEffect(() => {
        let timer;
        let cancelled = false;

        const load = async () => {
            try {
                const { data } = await djangoApi.get(`/quiz/generated/${quizId}/`);
                if (cancelled) return;
                if (data.status === 'ready') {
                    navigate('/quiz/play', { replace: true, state: { quizData: data.quiz_data } });
                } else if (data.status === 'generating') {
                    setMessage('Your quiz is still being generated...');
                    timer = setTimeout(load, 3000);
                } else {
                    setMessage(`This quiz could not be generated. ${data.error}`);
                }
            } catch (err) {
                if (!cancelled) setMessage(getApiErrorMessage(err, 'Could not load this quiz.'));
            }
        };

        load();
        return () => {
            cancelled = true;
            clearTimeout(timer);
        };
    }, [quizId, navigate]);

    return (
        <>
            <Navbar brandOnly />
            <div className="quiz-page">
                <p className="quiz-state-text">{message}</p>
                <p className="quiz-state-text"><Link to="/quiz/create">Create a new quiz</Link></p>
            </div>
        </>
    );
};

export default QuizById;
