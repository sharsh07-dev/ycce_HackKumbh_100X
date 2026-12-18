import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { installGoogleTranslateDomPatch } from './i18n/googleTranslatePatch';
import './i18n';
import './index.css';
import App from './App.tsx';

installGoogleTranslateDomPatch();

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
