import { createRoot } from 'react-dom/client';
import App from './App';
import './styles.css';

// Not wrapped in StrictMode on purpose: its dev double-mount would open and close a WebSocket
// and a microphone twice, which is noisy in the console.
createRoot(document.getElementById('root')!).render(<App />);
