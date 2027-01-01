import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faArrowRight, faEnvelope } from '@fortawesome/free-solid-svg-icons';
import { useAuth } from '../../context/AuthContext';
import '../Onboarding/Onboarding.css';

const RESEND_SECONDS = 60;

/** Shown after an email sign-up. Verifying is a link, and nobody has to wait for it. */
const CheckInbox = () => {
    const navigate = useNavigate();
    const location = useLocation();
    const { user, resendVerificationEmail } = useAuth();
    const [wait, setWait] = useState(RESEND_SECONDS);
    const [message, setMessage] = useState('');

    useEffect(() => {
        if (wait <= 0) return undefined;
        const timer = setTimeout(() => setWait((s) => s - 1), 1000);
        return () => clearTimeout(timer);
    }, [wait]);

    const resend = async () => {
        setMessage('');
        setWait(RESEND_SECONDS);
        try {
            await resendVerificationEmail();
            setMessage('Sent again.');
        } catch (err) {
            setMessage(typeof err === 'string' ? err : 'Could not send it just now.');
        }
    };

    return (
        <main className="ob">
            <header className="ob-top">
                <span className="ob-logo"><img src="/assets/logo-blue.png" alt="" />Ocasia</span>
            </header>
            <section className="ob-body">
                <div className="ob-badge"><FontAwesomeIcon icon={faEnvelope} /></div>
                <h1>Check your inbox</h1>
                <p className="ob-lead">
                    We sent a verification link to <strong>{user?.email}</strong>.
                </p>
                <button type="button" className="ob-primary"
                    onClick={() => navigate(location.state?.from || '/dashboard', { replace: true })}>
                    Continue <FontAwesomeIcon icon={faArrowRight} />
                </button>
                <p className="ob-note">
                    Didn't get it? Look in spam, or{' '}
                    <button type="button" className="ob-link" onClick={resend} disabled={wait > 0}>
                        {wait > 0 ? `resend in ${wait}s` : 'resend it'}
                    </button>.
                    <br />
                    Wrong address? <Link className="ob-link" to="/profile">Change it</Link>
                </p>
                <p className="ob-note" role="status">{message}</p>
            </section>
        </main>
    );
};

export default CheckInbox;
