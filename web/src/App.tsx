import AgentApp from './AgentApp';
import UserApp from './UserApp';

/** No router: nginx serves index.html for / and /agent, we pick by pathname. */
export default function App() {
  const path = location.pathname.replace(/\/+$/, '');
  return path === '/agent' ? <AgentApp /> : <UserApp />;
}
