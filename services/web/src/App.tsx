// The only page for now: the Aurora background, the name and a "coming soon" line. No buttons, no logic.
export default function App() {
  return (
    <main className="aurora">
      <div className="aurora__glow aurora__glow--teal" aria-hidden="true" />
      <div className="aurora__glow aurora__glow--violet" aria-hidden="true" />
      <div className="aurora__glow aurora__glow--coral" aria-hidden="true" />
      <div className="relative text-center">
        <h1 className="font-display text-5xl font-bold tracking-tight text-foreground sm:text-7xl">
          Wingmate
        </h1>
        <p className="mt-4 font-body text-xl font-normal text-foreground/75 sm:text-2xl">בקרוב</p>
      </div>
    </main>
  );
}
