import { useState, type FormEvent } from 'react';
import {
  createUserWithEmailAndPassword, GoogleAuthProvider, reload, sendEmailVerification,
  sendPasswordResetEmail, signInWithEmailAndPassword, signInWithPopup, type User,
} from '@firebase/auth';
import { ArrowLeft, HeartPulse, ShieldCheck } from 'lucide-react';
import { firebaseAuth } from '../api/firebase';

export default function SignIn({ initialMode, identity, error, logout, retrySession }: {
  initialMode: 'login' | 'register'; identity: User | null; error: string; logout: () => unknown; retrySession: () => void;
}) {
  const [mode, setMode] = useState<'login' | 'register' | 'reset'>(initialMode);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [visiblePassword, setVisiblePassword] = useState(false);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const pendingVerification = identity && !identity.emailVerified;

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setMessage('');
    try { await action(); }
    catch { setMessage('We couldn’t complete that request. Check your details and try again.'); }
    finally { setBusy(false); }
  }

  function changeMode(next: typeof mode) {
    setMode(next);
    setPassword('');
    setConfirmation('');
    setVisiblePassword(false);
    setMessage('');
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const auth = firebaseAuth;
    if (!auth) return;
    if (mode === 'register' && password !== confirmation) {
      setMessage('The passwords do not match.');
      return;
    }
    const address = email.trim();
    void run(async () => {
      if (mode === 'reset') {
        try { await sendPasswordResetEmail(auth, address); } catch { /* Keep account existence private. */ }
        setMessage('If an account exists for this email, you’ll receive a reset link.');
      } else if (mode === 'register') {
        const { user } = await createUserWithEmailAndPassword(auth, address, password);
        await sendEmailVerification(user);
      } else {
        await signInWithEmailAndPassword(auth, address, password);
      }
    });
  }

  return (
    <div className="auth-page">
      <div className="auth-visual">
        <a href="/" className="brand"><HeartPulse /> HealthVerse AI</a>
        <div><ShieldCheck size={36} /><h1>Care starts with a connection.</h1><p>One secure place for your records, appointments and care team.</p></div>
      </div>
      <div className="auth-main"><div className="auth-card">
        <a href="/" className="back-link"><ArrowLeft size={16} /> Back to HealthVerse</a>
        <h2>{pendingVerification ? 'Verify your email' : identity ? 'Open your workspace' : mode === 'register' ? 'Create your account' : mode === 'reset' ? 'Reset your password' : 'Welcome back'}</h2>
        <p>{pendingVerification ? 'Open the verification link in your inbox, then return here.' : identity ? 'Your account is signed in.' : 'Use the same sign-in for every HealthVerse workspace.'}</p>
        {!firebaseAuth && <p role="status">Sign-in is temporarily unavailable.</p>}
        {pendingVerification ? <>
          <button disabled={busy} onClick={() => void run(async () => {
            await reload(identity);
            if (!identity.emailVerified) setMessage('Your email is still awaiting verification.');
            else await identity.getIdToken(true);
          })}>I verified my email</button>
          <button className="subtle" disabled={busy} onClick={() => void run(async () => {
            await sendEmailVerification(identity);
            setMessage('Verification email sent.');
          })}>Resend email</button>
          <button className="subtle" onClick={logout}>Use a different account</button>
        </> : identity ? <>
          <button onClick={retrySession}>Try opening workspace again</button>
          <button className="subtle" onClick={logout}>Use a different account</button>
        </> : <>
          {mode !== 'reset' && <button className="google-button" disabled={busy || !firebaseAuth}
            onClick={() => firebaseAuth && void run(() => signInWithPopup(firebaseAuth!, new GoogleAuthProvider()))}>
            <span aria-hidden="true">G</span> Continue with Google
          </button>}
          <form className="auth-fields" onSubmit={submit}>
            <label>Email address<input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
            {mode !== 'reset' && <>
              <label htmlFor="account-password">Password</label>
              <div className="auth-password">
                <input id="account-password" type={visiblePassword ? 'text' : 'password'} autoComplete={mode === 'register' ? 'new-password' : 'current-password'} minLength={mode === 'register' ? 8 : undefined} aria-describedby={mode === 'register' ? 'password-hint' : undefined} required value={password} onChange={(e) => setPassword(e.target.value)} />
                <button type="button" className="subtle" onClick={() => setVisiblePassword(!visiblePassword)}>{visiblePassword ? 'Hide password' : 'Show password'}</button>
              </div>
              {mode === 'register' && <>
                <p id="password-hint" className="form-hint">Use at least 8 characters.</p>
                <label>Confirm password<input type={visiblePassword ? 'text' : 'password'} autoComplete="new-password" required value={confirmation} onChange={(e) => setConfirmation(e.target.value)} /></label>
              </>}
            </>}
            <button disabled={busy || !firebaseAuth}>{mode === 'reset' ? 'Send reset link' : mode === 'register' ? 'Create account' : 'Sign in'}</button>
          </form>
          <div className="auth-links">
            {mode === 'login' && <button className="subtle" onClick={() => changeMode('reset')}>Forgot password?</button>}
            <button className="subtle" onClick={() => changeMode(mode === 'login' ? 'register' : 'login')}>{mode === 'login' ? 'Create an account' : 'Back to sign in'}</button>
          </div>
        </>}
        {(message || error) && <p role="status" className="auth-message">{message || error}</p>}
      </div></div>
    </div>
  );
}
