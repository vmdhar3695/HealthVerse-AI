import { createUserWithEmailAndPassword, GoogleAuthProvider, sendEmailVerification, signInWithPopup, signOut } from '@firebase/auth';
import { ArrowLeft, CheckCircle2, HeartPulse, KeyRound, ShieldCheck } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { apiRequest, ApiRequestError } from '../api/client';
import { firebaseAuth } from '../api/firebase';

interface InvitePreview {
  email: string;
  role: string;
  hospital_id: string;
  hospital_name: string;
  hospital_city: string;
  full_name: string;
  specialization: string;
  email_verified: boolean;
  claimed: boolean;
}

function extractInviteToken(): string {
  const fromQuery = new URLSearchParams(window.location.search).get('token')?.trim();
  if (fromQuery) return fromQuery;
  const hash = window.location.hash || '';
  const qIdx = hash.indexOf('?');
  if (qIdx >= 0) {
    const fromHash = new URLSearchParams(hash.slice(qIdx + 1)).get('token')?.trim();
    if (fromHash) return fromHash;
  }
  return '';
}

export default function AcceptInvite() {
  const token = extractInviteToken();
  const [loading, setLoading] = useState(true);
  const [invite, setInvite] = useState<InvitePreview | null>(null);
  const [error, setError] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [passwordDone, setPasswordDone] = useState(false);

  useEffect(() => {
    if (!token) {
      setError('Missing invitation token. Open the link directly from your HealthVerse invitation email.');
      setLoading(false);
      return;
    }
    void (async () => {
      try {
        const res = await apiRequest<InvitePreview>(`/auth/invite/${encodeURIComponent(token)}`);
        setInvite(res);
      } catch (cause) {
        setError(cause instanceof ApiRequestError && cause.detail ? cause.detail : 'This invitation link is invalid or expired.');
      } finally {
        setLoading(false);
      }
    })();
  }, [token]);

  async function continueWithGoogle() {
    if (!firebaseAuth || !invite) return;
    setBusy(true);
    setError('');
    try {
      const provider = new GoogleAuthProvider();
      provider.setCustomParameters({ login_hint: invite.email });
      const cred = await signInWithPopup(firebaseAuth, provider);
      const signedEmail = (cred.user.email || '').trim().toLowerCase();
      if (signedEmail && signedEmail !== invite.email.trim().toLowerCase()) {
        await signOut(firebaseAuth);
        setError(`Signed in as ${signedEmail}, but this invitation is for ${invite.email}. Select ${invite.email} in Google or set a password below.`);
        return;
      }
      await apiRequest(`/auth/invite/${encodeURIComponent(token)}/complete?method=google`, { method: 'POST' });
      location.replace('/workspace');
    } catch {
      setError(`Google sign-in failed. Make sure you select ${invite.email} or try creating a password below.`);
    } finally {
      setBusy(false);
    }
  }

  async function createPassword(ev: FormEvent) {
    ev.preventDefault();
    if (!firebaseAuth || !invite) return;
    if (password.length < 8) {
      setError('Password must be at least 8 characters.');
      return;
    }
    if (password !== confirm) {
      setError('Passwords do not match.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const cred = await createUserWithEmailAndPassword(firebaseAuth, invite.email, password);
      await sendEmailVerification(cred.user);
      await apiRequest(`/auth/invite/${encodeURIComponent(token)}/complete?method=password`, { method: 'POST' });
      setPasswordDone(true);
      setMessage('Password created and Firebase confirmation link sent! Confirm the Firebase email or click "Continue with Google" below to enter your portal right away.');
    } catch {
      setError('Could not create password (an account may already exist for this email). Try "Continue with Google" or sign in on /login.');
    } finally {
      setBusy(false);
    }
  }

  const portalInfo = invite?.role === 'doctor'
    ? { label: 'Doctor Clinical Portal', badgeBg: '#ccfbf1', badgeFg: '#0f766e', accent: '#0d9488', desc: 'Review today’s consultations, consented patient HealthTwins, AI report summaries, and digital prescriptions.' }
    : invite?.role === 'patient'
      ? { label: 'Patient Health Portal', badgeBg: '#d1fae5', badgeFg: '#047857', accent: '#059669', desc: 'Explore your interactive HealthTwin, manage verified FHIR Health Passport records, consent permissions, and live appointments.' }
      : { label: 'Hospital Admin Portal', badgeBg: '#dbeafe', badgeFg: '#1d4ed8', accent: '#2563eb', desc: 'Manage hospital departments, doctors, appointments, live OP queues, beds, and staff workflows.' };

  const currentSignedEmail = (firebaseAuth?.currentUser?.email || '').trim().toLowerCase();
  const matchesSignedEmail = Boolean(invite && currentSignedEmail && currentSignedEmail === invite.email.trim().toLowerCase() && firebaseAuth?.currentUser?.emailVerified);

  async function enterAsSignedUser() {
    if (!invite) return;
    setBusy(true);
    setError('');
    try {
      await apiRequest(`/auth/invite/${encodeURIComponent(token)}/complete?method=google`, { method: 'POST' });
      location.replace('/workspace');
    } catch {
      setError('Could not complete workspace transition. Try Continue with Google below.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-visual">
        <a href="/" className="brand"><HeartPulse /> HealthVerse AI</a>
        <div>
          <ShieldCheck size={36} />
          <h1>Welcome to {portalInfo.label}.</h1>
          <p>{portalInfo.desc}</p>
        </div>
      </div>

      <div className="auth-main">
        <div className="auth-card">
          <a href="/" className="back-link"><ArrowLeft size={16} /> Back to HealthVerse</a>

          {loading ? (
            <p role="status" style={{ marginTop: 20 }}>Verifying your invitation link…</p>
          ) : error && !invite ? (
            <>
              <h2>Invitation unavailable</h2>
              <p className="auth-message" role="alert">{error}</p>
              <a className="btn-primary" href="/login" style={{ display: 'inline-block', marginTop: 12 }}>Go to Sign in</a>
            </>
          ) : invite ? (
            <>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 14 }}>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '6px 12px', borderRadius: 999, background: '#ecfdf5', color: '#047857', fontSize: 12.5, fontWeight: 700 }}>
                  <CheckCircle2 size={14} /> Email Verified &amp; Linked
                </span>
                <span style={{ display: 'inline-flex', alignItems: 'center', padding: '6px 12px', borderRadius: 999, background: portalInfo.badgeBg, color: portalInfo.badgeFg, fontSize: 12.5, fontWeight: 700 }}>
                  {portalInfo.label}
                </span>
              </div>
              <h2>Activate {portalInfo.label}</h2>
              <p>
                <strong>{invite.full_name || invite.email}</strong>
                {invite.specialization ? ` · ${invite.specialization}` : ''}
                {' · '}
                {invite.hospital_name}
                {invite.hospital_city ? ` (${invite.hospital_city})` : ''}
              </p>

              {matchesSignedEmail && (
                <button
                  type="button"
                  style={{ width: '100%', padding: '12px 16px', borderRadius: 10, border: 'none', background: portalInfo.accent, color: '#ffffff', fontWeight: 700, cursor: 'pointer', marginBottom: 10 }}
                  disabled={busy}
                  onClick={() => void enterAsSignedUser()}
                >
                  Open {portalInfo.label} as {invite.email} &rarr;
                </button>
              )}

              {currentSignedEmail && !matchesSignedEmail && (
                <p className="form-hint" style={{ marginBottom: 10, color: '#b45309', background: '#fffbeb', padding: '8px 10px', borderRadius: 8 }}>
                  Currently signed in as <strong>{currentSignedEmail}</strong> in this browser. Clicking Continue with Google will switch you to <strong>{invite.email}</strong>.
                </p>
              )}

              <button type="button" className="google-button" disabled={busy || !firebaseAuth} onClick={() => void continueWithGoogle()}>
                <span aria-hidden="true">G</span> Continue with Google ({invite.email})
              </button>

              <hr style={{ margin: '16px 0' }} />

              {!passwordDone ? (
                <form className="auth-fields" onSubmit={createPassword}>
                  <p className="form-hint" style={{ marginBottom: 10 }}>
                    <KeyRound size={14} style={{ verticalAlign: -2, marginRight: 5 }} />
                    Or create a password for {portalInfo.label} (Google sign-in also works):
                  </p>
                  <label>
                    Invited Email
                    <input type="email" value={invite.email} disabled />
                  </label>
                  <label>
                    Create Password (min 8 chars)
                    <input type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
                  </label>
                  <label>
                    Confirm Password
                    <input type="password" required minLength={8} value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" />
                  </label>
                  <button type="submit" disabled={busy || !firebaseAuth}>Set Password &amp; Activate</button>
                </form>
              ) : (
                <div className="auth-message" role="status">
                  {message}
                  <div style={{ marginTop: 10 }}>
                    <a className="btn-primary" href="/workspace">Open {portalInfo.label}</a>
                  </div>
                </div>
              )}

              {error && <p role="alert" className="auth-message" style={{ marginTop: 12 }}>{error}</p>}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
