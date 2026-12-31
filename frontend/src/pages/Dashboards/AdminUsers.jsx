import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import AdminAppShell from '../../components/AppShell/AdminAppShell';
import { useAuth } from '../../context/AuthContext';
import { dashboardService } from '../../services/dashboard';
import { getApiErrorMessage } from '../../services/api';
import './AdminDashboard.css';

const nfmt = (v) => (typeof v === 'number' ? v.toLocaleString() : (v ?? '0'));

export default function AdminUsers() {
  const navigate = useNavigate();
  const { isAuthenticated, getUserRole } = useAuth();
  const [users, setUsers] = useState([]);
  const [loadingUsers, setLoadingUsers] = useState(true);

  useEffect(() => {
    if (!isAuthenticated) {
      navigate('/auth/login');
      return;
    }
    if (getUserRole() !== 'admin') navigate('/dashboard');
  }, [isAuthenticated, getUserRole, navigate]);

  useEffect(() => {
    if (!isAuthenticated || getUserRole() !== 'admin') return;

    dashboardService.getAdminUsers()
      .then(setUsers)
      .catch(console.error)
      .finally(() => setLoadingUsers(false));
  }, [isAuthenticated, getUserRole]);

  const [pending, setPending] = useState(null); // { user } or { entry }, awaiting confirmation
  const [deleted, setDeleted] = useState([]);
  const [restoreError, setRestoreError] = useState('');
  const [removing, setRemoving] = useState(false);
  const [removeError, setRemoveError] = useState('');
  const dialogRef = useRef(null);

  useEffect(() => {
    if (pending) dialogRef.current?.showModal();
  }, [pending]);

  const closeDialog = () => {
    setPending(null);
    setRemoveError('');
  };

  const loadDeleted = () => dashboardService.getDeletedUsers().then(setDeleted).catch(console.error);

  useEffect(() => {
    if (!isAuthenticated || getUserRole() !== 'admin') return;
    loadDeleted();
  }, [isAuthenticated, getUserRole]);

  const handleRestore = async (entry) => {
    setRestoreError('');
    try {
      await dashboardService.restoreUser(entry.id);
      setUsers(await dashboardService.getAdminUsers());
      await loadDeleted();
    } catch (err) {
      setRestoreError(getApiErrorMessage(err, 'Could not restore this account.'));
    }
  };

  const confirmRemove = async () => {
    setRemoving(true);
    setRemoveError('');
    try {
      if (pending.entry) {
        await dashboardService.purgeUser(pending.entry.id);
      } else {
        await dashboardService.removeUser(pending.user.id);
        setUsers((prev) => prev.filter((u) => u.id !== pending.user.id));
      }
      await loadDeleted();
      closeDialog();
    } catch (err) {
      setRemoveError(getApiErrorMessage(err, 'Could not remove this user.'));
    } finally {
      setRemoving(false);
    }
  };

  return (
    <AdminAppShell>
      <main className="db-main">
        <div className="db-page-header">
          <h1>User Management</h1>
          <p>View user-level engagement across quiz, flashcards, and chat.</p>
        </div>

        {loadingUsers ? (
          <div className="db-card">
            <div style={{ textAlign: 'center', padding: '48px 24px', color: 'var(--text-secondary)' }}>
              <p>Loading users...</p>
            </div>
          </div>
        ) : users.length === 0 ? (
          <div className="db-card">
            <div style={{ textAlign: 'center', padding: '48px 24px' }}>
              <p style={{ color: 'var(--text-secondary)', marginBottom: '16px' }}>No users found.</p>
            </div>
          </div>
        ) : (
          <div className="db-table-wrap">
            <table className="db-table">
              <thead>
                <tr>
                  <th>Username</th>
                  <th>Email</th>
                  <th>Joined</th>
                  <th>Quizzes</th>
                  <th>Flashcards</th>
                  <th>Chats</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id}>
                    <td data-label="Username" style={{ color: 'var(--text-primary)', fontWeight: 600 }}>{u.username}</td>
                    <td data-label="Email">{u.email}</td>
                    <td data-label="Joined">{u.date_joined}</td>
                    <td data-label="Quizzes" style={{ textAlign: 'center', color: 'var(--text-primary)', fontWeight: 600 }}>{nfmt(u.total_quizzes ?? 0)}</td>
                    <td data-label="Flashcards" style={{ textAlign: 'center', color: 'var(--text-primary)', fontWeight: 600 }}>{nfmt(u.total_flashcard_sets ?? 0)}</td>
                    <td data-label="Chats" style={{ textAlign: 'center', color: 'var(--text-primary)', fontWeight: 600 }}>{nfmt(u.total_chats ?? 0)}</td>
                    <td data-label="Status">
                      <span className={`db-badge ${u.is_email_verified ? 'db-badge-green' : 'db-badge-gray'}`}>
                        {u.is_email_verified ? 'Verified' : 'Unverified'}
                      </span>
                    </td>
                    <td data-label="Actions">
                      <div style={{ display: 'flex', gap: 'var(--spacing-xs)' }}>
                        <button
                          className="db-btn db-btn-ghost db-btn-sm"
                          title="View user details"
                          onClick={() => navigate(`/admin-dashboard/user/${u.id}`)}
                        >
                          View
                        </button>
                        <button
                          className="db-btn db-btn-danger db-btn-sm"
                          onClick={() => setPending({ user: u })}
                          title="Remove user account"
                        >
                          Remove
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {deleted.length > 0 && (
          <>
            <div className="db-page-header">
              <h2>Deleted accounts</h2>
              <p>Restore an account with its work, or delete the saved copy for good.</p>
            </div>
            {restoreError && <p role="alert" style={{ color: '#ef4444' }}>{restoreError}</p>}
            <div className="db-table-wrap">
              <table className="db-table">
                <thead>
                  <tr>
                    <th>Username</th>
                    <th>Email</th>
                    <th>Deleted</th>
                    <th>By</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {deleted.map((entry) => (
                    <tr key={entry.id}>
                      <td data-label="Username">{entry.username}</td>
                      <td data-label="Email">{entry.email}</td>
                      <td data-label="Deleted">{new Date(entry.deleted_at).toLocaleString()}</td>
                      <td data-label="By">{entry.deleted_by}</td>
                      <td data-label="Actions">
                        <div style={{ display: 'flex', gap: 'var(--spacing-xs)' }}>
                          <button className="db-btn db-btn-ghost db-btn-sm" onClick={() => handleRestore(entry)}>
                            Restore
                          </button>
                          <button className="db-btn db-btn-danger db-btn-sm" onClick={() => setPending({ entry })}>
                            Delete permanently
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {pending && (
          <dialog
            ref={dialogRef}
            className="db-confirm"
            aria-labelledby="confirm-remove-title"
            onCancel={(e) => { e.preventDefault(); if (!removing) closeDialog(); }}
          >
            <h2 id="confirm-remove-title">
              {pending.entry
                ? `Delete ${pending.entry.username} permanently?`
                : `Remove ${pending.user.username}?`}
            </h2>
            <p>
              {pending.entry ? (
                <>The saved copy of <strong>{pending.entry.email}</strong> is erased. It cannot be restored.</>
              ) : (
                <>
                  <strong>{pending.user.email}</strong> is signed out and their account and work are
                  removed. You can restore it from Deleted accounts.
                </>
              )}
            </p>
            {removeError && <p className="db-confirm-error" role="alert">{removeError}</p>}
            <div className="db-confirm-actions">
              <button className="db-btn db-btn-ghost db-btn-sm" onClick={closeDialog} disabled={removing}>
                Cancel
              </button>
              <button className="db-btn db-btn-danger db-btn-sm" onClick={confirmRemove} disabled={removing}>
                {removing ? 'Working…' : pending.entry ? 'Delete permanently' : 'Remove user'}
              </button>
            </div>
          </dialog>
        )}
      </main>
    </AdminAppShell>
  );
}
