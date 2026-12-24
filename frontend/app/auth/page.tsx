import { BackstageAvatar } from "../backstage-avatar";
import { SubmitButton } from "../submit-button";
import { ThemeToggle } from "../theme-toggle";
import { signInWithGoogle } from "./actions";

export default async function AuthPage({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const params = await searchParams;
  return <main className="auth-page">
    <ThemeToggle />
    <section className="auth-card">
      <a className="brand auth-brand" href="/"><BackstageAvatar size={30} /> backstage<span className="brand-period">.</span></a>
      <div className="auth-kicker">BEFORE THE MOMENTS THAT MATTER</div>
      <h1>Practice where<br /><em>no one’s watching.</em></h1>
      <p className="auth-intro">Rehearse an interview, a negotiation or a hard conversation out loud with AI, and get feedback after every take.</p>
      {params.error && <div className="auth-alert" role="alert">{params.error}</div>}
      <form action={signInWithGoogle}><SubmitButton className="google-button"><GoogleMark /> Continue with Google</SubmitButton></form>
      <div className="auth-footnote">Your practice stays yours. Always.</div>
    </section>
    <aside className="auth-aside"><div className="auth-orbit orbit-one" /><div className="auth-orbit orbit-two" /><div className="auth-aside-content"><div className="auth-emblem"><BackstageAvatar size={104} /></div><div className="aside-label">TAKE IT FROM THE TOP</div><blockquote>“Every great<br />performance starts<br />with a <em>rehearsal.</em>”</blockquote><div className="aside-rule" /><p>Say it out loud, hear how it lands,<br />and try again until it feels easy.</p></div><div className="aside-bottom">BACKSTAGE <span>·</span> PRACTICE OUT LOUD</div></aside>
  </main>;
}

function GoogleMark() {
  return <svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18"><path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.27-4.74 3.27-8.1Z"/><path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.65l-3.57-2.77c-.99.66-2.25 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.15v2.84A11 11 0 0 0 12 23Z"/><path fill="#FBBC05" d="M5.84 14.11A6.6 6.6 0 0 1 5.5 12c0-.73.12-1.44.34-2.11V7.05H2.15A11 11 0 0 0 1 12c0 1.78.43 3.46 1.15 4.95l3.69-2.84Z"/><path fill="#EA4335" d="M12 5.36c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.05 14.97 1 12 1a11 11 0 0 0-9.85 6.05l3.69 2.84C6.71 7.29 9.14 5.36 12 5.36Z"/></svg>;
}
