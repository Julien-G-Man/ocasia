import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import authService from '../services/auth';

/**
 * Asks for a new address; nothing changes until its confirmation link is used.
 * `children` sit at the left of the row whose right end opens this.
 */
const EmailChange = ({ children }) => {
    const { user, setAccount } = useAuth();
    const [open, setOpen] = useState(false);
    const [email, setEmail] = useState('');
    const [password, setPassword] = useState('');
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState({ ok: '', err: '' });

    const run = async (action, ok) => {
        setBusy(true);
        setMessage({ ok: '', err: '' });
        try {
            const account = await action();
            if (account) setAccount(account);
            setMessage({ ok, err: '' });
            return true;
        } catch (err) {
            setMessage({ ok: '', err: typeof err === 'string' ? err : 'That did not work. Please try again.' });
            return false;
        } finally {
            setBusy(false);
        }
    };

    const submit = async (e) => {
        e.preventDefault();
        const sent = await run(() => authService.requestEmailChange(email.trim(), password), '');
        if (sent) {
            setOpen(false);
            setEmail('');
            setPassword('');
        }
    };

    let body;
    if (user?.pending_email) {
        body = (
            <>
                <span className="db-feedback">
                    Waiting for you to confirm <strong>{user.pending_email}</strong>. Check that inbox; the link lasts 1 hour.
                </span>
                <div className="db-actions">
                    <button type="button" className="db-btn db-btn-ghost db-btn-sm" disabled={busy}
                        onClick={() => run(() => authService.resendEmailChange(), 'Sent again.')}>Resend</button>
                    <button type="button" className="db-btn db-btn-ghost db-btn-sm" disabled={busy}
                        onClick={() => run(() => authService.cancelEmailChange(), 'Change cancelled.')}>Cancel change</button>
                </div>
            </>
        );
    } else if (user?.has_password === false) {
        body = (
            <span className="db-feedback">
                To change your email, first set a password with <Link to="/auth/forgot-password">Forgot password</Link>.
            </span>
        );
    } else if (open) {
        body = (
            <form className="db-form" onSubmit={submit}>
                <div className="db-form-row">
                    <div className="db-field">
                        <label htmlFor="new-email">New email</label>
                        <input id="new-email" type="email" value={email} autoComplete="off" required
                            onChange={(e) => setEmail(e.target.value)} />
                    </div>
                    <div className="db-field">
                        <label htmlFor="email-password">Your password</label>
                        <input id="email-password" type="password" value={password} autoComplete="current-password"
                            required onChange={(e) => setPassword(e.target.value)} />
                    </div>
                </div>
                <div className="db-actions">
                    <button type="submit" className="db-btn db-btn-primary db-btn-sm" disabled={busy}>
                        {busy ? 'Sending…' : 'Send confirmation link'}
                    </button>
                    <button type="button" className="db-btn db-btn-ghost db-btn-sm" onClick={() => setOpen(false)}>
                        Cancel
                    </button>
                </div>
            </form>
        );
    }

    return (
        <div className="db-email-change">
            <div className="db-actions db-email-change-row">
                {children}
                {!open && !user?.pending_email && user?.has_password !== false && (
                    <button type="button" className="db-btn db-btn-ghost" onClick={() => setOpen(true)}>
                        Change email
                    </button>
                )}
            </div>
            {body}
            {message.ok && <span className="db-feedback db-feedback-ok" role="status">{message.ok}</span>}
            {message.err && <span className="db-feedback db-feedback-err" role="alert">{message.err}</span>}
        </div>
    );
};

export default EmailChange;
