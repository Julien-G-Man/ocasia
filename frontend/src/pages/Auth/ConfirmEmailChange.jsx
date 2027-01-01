import React, { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import authService from '../../services/auth';
import './VerifyEmail.css';

/** Confirms on a button press, so mail scanners that open links change nothing. */
const ConfirmEmailChange = () => {
    const [params] = useSearchParams();
    const { user, logout } = useAuth();
    const [busy, setBusy] = useState(false);
    const [done, setDone] = useState(false);
    const [error, setError] = useState('');

    const confirm = async () => {
        setBusy(true);
        setError('');
        try {
            const { user_id: changed } = await authService.confirmEmailChange(params.get('uid'), params.get('token'));
            setDone(true);
            // The server ended every session; drop this one if it was that account's.
            if (user?.id === changed) await logout();
        } catch (err) {
            setError(typeof err === 'string' ? err : 'Could not confirm. Please try again.');
        } finally {
            setBusy(false);
        }
    };

    return (
        <div className="verify-container">
            <div className="verify-wrapper">
                <img src="/assets/logo-blue.png" alt="Ocasia" className="verify-logo" />
                {done ? (
                    <>
                        <h1>Email changed</h1>
                        <p>Sign in again with your new address.</p>
                        <Link to="/auth/login" className="verify-btn">Sign in</Link>
                    </>
                ) : (
                    <>
                        <h1>Confirm your new email</h1>
                        <p>You'll be signed out everywhere and sign in with this address from now on.</p>
                        {error && <p role="alert">{error}</p>}
                        <button type="button" className="verify-btn" onClick={confirm} disabled={busy}>
                            {busy ? 'Confirming…' : 'Confirm'}
                        </button>
                        <Link to="/" className="verify-back">Back to home</Link>
                    </>
                )}
            </div>
        </div>
    );
};

export default ConfirmEmailChange;
