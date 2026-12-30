import { useState } from 'react';
import { ArrowRight, Building2, CalendarDays, Fingerprint, HeartPulse, MapPin, Menu, ShieldCheck, X } from 'lucide-react';
import BodyIllustration from '../components/BodyIllustration';

const services = [
  { icon: HeartPulse, title: 'HealthTwin', text: 'See your recorded measurements and trends on an interactive body map.' },
  { icon: Fingerprint, title: 'Health Passport', text: 'Keep reports together and choose which doctors can access them.' },
  { icon: MapPin, title: 'Care near you', text: 'Find nearby clinics and hospitals, then get directions.', href: '/find-care' },
  { icon: CalendarDays, title: 'Visits and live status', text: 'Book with a participating hospital and follow your visit from check-in to consultation.' },
];

export default function LandingPage({ signedIn }: { signedIn: boolean }) {
  const [open, setOpen] = useState(false);
  const account = signedIn ? '/workspace' : '/register';
  return <div className="landing landing-refresh">
    <nav className="landing-nav" aria-label="Main navigation">
      <a className="brand" href="/"><HeartPulse size={24} /> HealthVerse <b>AI</b></a>
      <button className="landing-menu subtle" aria-expanded={open} aria-controls="landing-links" aria-label={open ? 'Close menu' : 'Open menu'} onClick={() => setOpen(!open)}>{open ? <X size={20} /> : <Menu size={20} />}</button>
      <div id="landing-links" className={'landing-nav-links' + (open ? ' is-open' : '')}>
        <a href="#features" onClick={() => setOpen(false)}>Features</a><a href="/find-care">Find healthcare</a><a href="#how" onClick={() => setOpen(false)}>How it works</a><a href="#hospitals" onClick={() => setOpen(false)}>For hospitals</a>
      </div>
      <div className="landing-nav-actions"><a className="btn-outline" href={signedIn ? '/workspace' : '/login'}>{signedIn ? 'Workspace' : 'Sign in'}</a></div>
    </nav>
    <main>
      <section className="hero">
        <div className="hero-content">
          <span className="hero-eyebrow"><ShieldCheck size={16} /> Health records you control</span>
          <h1>Your health.<br /><em>In your hands.</em></h1>
          <p>Find care near you, keep your health records together, and share them with the doctors you choose.</p>
          <div className="hero-cta"><a className="btn-primary landing-action" href={account}>{signedIn ? 'Open workspace' : 'Create your account'} <ArrowRight size={17} /></a><a className="btn-outline landing-action" href="/find-care"><MapPin size={17} /> Find healthcare</a></div>
        </div>
        <figure className="clinic-hero">
          <img src="/images/clinic-consultation.webp" alt="A physician meeting with a patient in a bright clinic" width="1000" height="1100" />
          <a className="clinic-caption landing-action" href="#twin"><HeartPulse size={21} /><span>Explore HealthTwin<small>Your readings and trends</small></span><ArrowRight size={16} /></a>
        </figure>
      </section>
      <section className="landing-section" id="features">
        <h2>Tools for every step of your care</h2>
        <div className="module-grid">{services.map(({ icon: Icon, title, text, href }) => <article key={title} className="module-card"><div className="icon-box"><Icon size={22} /></div><h3>{title}</h3><p>{text}</p>{href && <a href={href}>Open the care directory <ArrowRight size={15} /></a>}</article>)}</div>
      </section>
      <section className="landing-section twin-preview" id="twin">
        <div className="svg-pane"><BodyIllustration /></div>
        <div><h2>See your health record take shape</h2><p>HealthTwin groups your recorded measurements by body system, so you can review changes over time and discuss them at your next visit.</p><a className="btn-primary landing-action" href={account}>Open your HealthTwin <ArrowRight size={17} /></a></div>
      </section>
      <section className="landing-section how-section" id="how">
        <h2>How it works</h2>
        <ol><li><strong>Create your account</strong><p>Continue with Google or verify your email.</p></li><li><strong>Build your health record</strong><p>Add a report or enter a measurement.</p></li><li><strong>Connect with your care team</strong><p>Book a visit and decide who can view your records.</p></li></ol>
      </section>
      <section className="hospital-cta" id="hospitals"><Building2 size={30} /><div><h2>One workspace for hospital teams</h2><p>Publish appointments and track visits from check-in through consultation.</p></div><a className="btn-outline landing-action" href="/hospital-application">Apply to partner <ArrowRight size={16} /></a></section>
    </main>
    <footer className="landing-footer"><strong>HealthVerse AI</strong><a href="/find-care#schemes">Government health schemes</a></footer>
  </div>;
}
