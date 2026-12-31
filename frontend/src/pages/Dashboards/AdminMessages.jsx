import React, { useEffect, useState } from 'react';
import AdminAppShell from '../../components/AppShell/AdminAppShell';
import { dashboardService } from '../../services/dashboard';
import './AdminDashboard.css';

export default function AdminMessages() {
  const [data, setData] = useState({ messages: [], total: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    dashboardService.getAdminContactMessages(200)
      .then(setData)
      .catch(() => setError('Could not load messages.'))
      .finally(() => setLoading(false));
  }, []);

  const emptyText = loading ? 'Loading messages...' : error || 'No messages yet.';

  return (
    <AdminAppShell>
      <main className="db-main">
        <div className="db-tab">
          <div className="db-page-header">
            <h1>Contact Messages</h1>
            <p>
              {data.total > data.messages.length
                ? `Latest ${data.messages.length} of ${data.total} messages from the contact form.`
                : 'Messages sent through the contact form.'}
            </p>
          </div>

          <div className="db-card">
            {data.messages.length === 0 ? (
              <p style={{ color: 'var(--text-secondary)', textAlign: 'center', padding: '48px' }}>
                {emptyText}
              </p>
            ) : (
              <div className="db-ratings-list">
                {data.messages.map((item) => (
                  <div key={item.id} style={{ padding: '16px 0', borderBottom: '1px solid rgba(128,128,128,0.2)' }}>
                    <p className="db-rating-actor">{item.title}</p>
                    <span className="db-rating-time">
                      {item.name} · <a href={`mailto:${item.email}`}>{item.email}</a> ·{' '}
                      {new Date(item.created_at).toLocaleString()}
                    </span>
                    <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', marginTop: '8px' }}>
                      {item.message}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </main>
    </AdminAppShell>
  );
}
