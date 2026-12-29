import React from 'react';
import ReactDOM from 'react-dom/client';
// Inter (the interface, since 2026-12-04), Barlow (the base CSS and the map's pop-ups) and Barlow Semi Condensed (the
// wordmark), bundled so no font is fetched from the internet
import '@fontsource-variable/inter';
import '@fontsource/barlow/400.css';
import '@fontsource/barlow/500.css';
import '@fontsource/barlow/600.css';
import '@fontsource/barlow/700.css';
import '@fontsource/barlow-semi-condensed/600.css';
import '@fontsource/barlow-semi-condensed/700.css';
import './styles/tokens.css';
import './styles/global.css';
import { applyTheme, initialTheme } from './hooks/useTheme';
import App from './App';

applyTheme(initialTheme());  // before the first paint: no flash of the other theme

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
