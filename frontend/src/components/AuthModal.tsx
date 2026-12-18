import React, { useState } from 'react';
import { GWUser, loginUser, setAuthToken } from '../api';

interface AuthModalProps {
  open: boolean;
  currentUser: GWUser | null;
  onClose: () => void;
  onAuthenticated: (user: GWUser | null) => void;
}

export const AuthModal: React.FC<AuthModalProps> = ({
  open,
  currentUser,
  onClose,
  onAuthenticated,
}) => {
  const [email, setEmail] = useState<string>('officer@jalnetra.in');
  const [password, setPassword] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await loginUser(email, password);
      onAuthenticated(res.user);
      setPassword('');
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = () => {
    setAuthToken(null);
    onAuthenticated(null);
    onClose();
  };

  return (
    <div style={styles.overlay} role="dialog" aria-modal="true" aria-label="Role Authentication">
      <div style={styles.box}>
        <div style={styles.header}>
          <div>
            <div style={styles.kicker}>JWT ROLE-BASED ACCESS</div>
            <h3 style={styles.title}>JalNetra Account &amp; Permissions</h3>
          </div>
          <button type="button" style={styles.closeBtn} onClick={onClose}>✕</button>
        </div>

        <div style={styles.body}>
          {currentUser ? (
            <div style={styles.signedInBox}>
              <div style={styles.rolePill}>{currentUser.role.toUpperCase()}</div>
              <div style={styles.nameText}>{currentUser.full_name}</div>
              <div style={styles.emailText}>{currentUser.email} · Scope: {currentUser.district_scope || 'Nagpur'}</div>
              <button type="button" className="jn-btn" style={styles.logoutBtn} onClick={handleLogout}>
                Sign Out
              </button>
            </div>
          ) : (
            <form onSubmit={handleLogin} style={styles.form}>
              <div style={styles.roleHint}>
                <div style={{ marginBottom: '0.4rem', fontWeight: 700, color: '#111827' }}>
                  Quick Demo Role Sign-In (1-Click):
                </div>
                <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                  {[
                    { label: 'Officer', email: 'officer@jalnetra.in' },
                    { label: 'Analyst', email: 'analyst@jalnetra.in' },
                    { label: 'Admin', email: 'admin@jalnetra.in' },
                  ].map((r) => (
                    <button
                      key={r.email}
                      type="button"
                      style={{
                        padding: '0.28rem 0.7rem',
                        borderRadius: '8px',
                        border: '1px solid #bfdbfe',
                        backgroundColor: email === r.email ? '#eff6ff' : '#ffffff',
                        color: '#0066ff',
                        fontSize: '0.72rem',
                        fontWeight: 700,
                        cursor: 'pointer',
                      }}
                      onClick={async () => {
                        setEmail(r.email);
                        setPassword('JalNetra@2026');
                        setLoading(true);
                        setError(null);
                        try {
                          const res = await loginUser(r.email, 'JalNetra@2026');
                          onAuthenticated(res.user);
                          setPassword('');
                          onClose();
                        } catch (err: unknown) {
                          setError(err instanceof Error ? err.message : 'Quick sign-in failed.');
                        } finally {
                          setLoading(false);
                        }
                      }}
                    >
                      Sign in as {r.label}
                    </button>
                  ))}
                </div>
              </div>

              <div style={styles.field}>
                <label style={styles.label}>EMAIL</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  style={styles.input}
                />
              </div>

              <div style={styles.field}>
                <label style={styles.label}>PASSWORD</label>
                <input
                  type="password"
                  required
                  placeholder="Enter password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  style={styles.input}
                />
              </div>

              {error && <div style={styles.error}>{error}</div>}

              <button type="submit" className="jn-btn" style={styles.submitBtn} disabled={loading}>
                {loading ? 'Signing in...' : 'Sign In with JWT'}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};

const styles: Record<string, React.CSSProperties> = {
  overlay: { position: 'fixed', inset: 0, backgroundColor: 'rgba(17, 24, 39, 0.55)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 9999, padding: '1rem' },
  box: { backgroundColor: '#ffffff', borderRadius: '18px', border: '1px solid #e5e7eb', width: '100%', maxWidth: '420px', boxShadow: '0 20px 40px rgba(17, 24, 39, 0.2)', overflow: 'hidden' },
  header: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', padding: '1rem 1.25rem', background: 'linear-gradient(135deg, #070d2d 0%, #0066ff 100%)', color: '#ffffff' },
  kicker: { fontSize: '0.66rem', fontWeight: 800, color: '#bfdbfe', letterSpacing: '0.06em' },
  title: { fontSize: '1.05rem', fontWeight: 800, color: '#ffffff', margin: '0.15rem 0 0' },
  closeBtn: { background: 'rgba(255,255,255,0.18)', color: '#ffffff', border: 'none', borderRadius: '9999px', width: '28px', height: '28px', cursor: 'pointer', fontWeight: 700 },
  body: { padding: '1.25rem' },
  form: { display: 'flex', flexDirection: 'column', gap: '0.85rem' },
  roleHint: { fontSize: '0.74rem', color: '#4e5d78', backgroundColor: '#f7faff', border: '1px solid #e2ebf8', borderRadius: '10px', padding: '0.65rem 0.75rem', lineHeight: 1.5 },
  field: { display: 'flex', flexDirection: 'column', gap: '0.25rem' },
  label: { fontSize: '0.68rem', fontWeight: 700, color: '#4e5d78' },
  input: { padding: '0.52rem 0.75rem', borderRadius: '8px', border: '1px solid #c7d9f3', fontSize: '0.85rem' },
  error: { padding: '0.55rem 0.75rem', borderRadius: '8px', backgroundColor: '#fee2e2', color: '#991b1b', fontSize: '0.78rem', fontWeight: 600 },
  submitBtn: { padding: '0.6rem 1rem', borderRadius: '8px', border: 'none', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.82rem', fontWeight: 700, cursor: 'pointer', boxShadow: '0 6px 16px -4px rgba(0,102,255,0.3)' },
  signedInBox: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: '0.45rem' },
  rolePill: { padding: '0.2rem 0.65rem', borderRadius: '9999px', backgroundColor: '#eff6ff', color: '#0066ff', fontSize: '0.72rem', fontWeight: 800 },
  nameText: { fontSize: '1rem', fontWeight: 800, color: '#111827' },
  emailText: { fontSize: '0.8rem', color: '#6b7280', marginBottom: '0.5rem' },
  logoutBtn: { padding: '0.45rem 1rem', borderRadius: '9999px', border: '1px solid #d1d5db', backgroundColor: '#ffffff', fontSize: '0.78rem', fontWeight: 700, cursor: 'pointer' },
};
