import { useId, type ReactNode } from 'react';

export default function BodyIllustration({ children }: { children?: ReactNode }) {
  const gradient = useId();
  return <svg viewBox="0 0 200 275" className="body-illustration" role="img" aria-label="Illustration of the human body and major body systems">
    <defs><linearGradient id={gradient} x2="1" y2="1"><stop stopColor="#a0ffde" stopOpacity=".35" /><stop offset="1" stopColor="#5dd3e3" stopOpacity=".08" /></linearGradient></defs>
    <ellipse cx="100" cy="258" rx="54" ry="8" fill="#6ae6c8" opacity=".13" />
    <circle cx="100" cy="128" r="77" fill="none" stroke="#65c5bd" opacity=".28" />
    <circle cx="100" cy="128" r="62" fill="none" stroke="#65c5bd" opacity=".2" strokeDasharray="3 5" />
    <path d="M82 27C82 4 118 4 118 27c0 11-5 17-11 21v9l20 5c10 2 14 12 16 22l12 53c3 10-7 14-10 6l-15-43-4 37-3 27 7 77c1 12-12 15-15 4l-15-70-15 70c-3 11-16 8-15-4l7-77-3-27-4-37-15 43c-3 8-13 4-10-6l12-53c2-10 6-20 16-22l20-5v-9c-6-4-11-10-11-21Z" fill={'url(#' + gradient + ')'} stroke="#78eed3" strokeWidth="1.5" />
    <path d="M100 62v102m-13-92c-19 13-14 39 9 34V75m17-3c19 13 14 39-9 34V75" fill="none" stroke="#79ddcf" opacity=".55" />
    <path d="M100 113c-22-13-7-31 0-18 9-13 23 5 0 18Z" fill="#f4af98" opacity=".85" />
    <path d="M85 121c12 9 24-1 32-7 6 21-16 33-32 17Zm7 22c-10-9-17 8-9 13 6 3 11-5 9-13Zm16 0c10-9 17 8 9 13-6 3-11-5-9-13Z" fill="#61dec7" opacity=".55" />
    {children}
  </svg>;
}
