// Cross-workspace links use document navigation to isolate styles and session providers.
export default function App() {
  const path = window.location.pathname;
  if (/^\/studio\/?$/.test(path)) {
    const Studio = require('./Studio').default;
    return <Studio />;
  }
  if (/^\/(login|enterprise|admin)(?:\/|$)/.test(path)
      || /^\/creator(?:\/(content|demand|offers))?\/?$/.test(path)) {
    const Console = require('./ConsoleApp').default;
    return <Console />;
  }
  const Community = require('./CommunityApp').default;
  return <Community />;
}
