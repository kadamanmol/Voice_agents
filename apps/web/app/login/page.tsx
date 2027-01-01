const PROBLEMS: Record<string, string> = {
  service: "The login service could not be reached. Try again in a minute.",
  failed: "The sign-in did not work. Try again.",
  email: "Your login did not share an email address, and we need one.",
};

export default async function Login({ searchParams }: { searchParams: Promise<{ problem?: string }> }) {
  const { problem } = await searchParams;
  return (
    <main>
      <h1>Make your voice agent sound more human</h1>
      <p className="lead">Score its real calls, fix what sounds robotic, and release the fix step by step.</p>
      {problem && <p className="error" role="alert">{PROBLEMS[problem] ?? PROBLEMS.failed}</p>}
      {/* A plain link, because this address leaves the app. */}
      <a className="button" href="/api/auth/login">Sign in</a>
    </main>
  );
}
