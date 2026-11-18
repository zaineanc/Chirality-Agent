import React from 'react';
import ReactDOM from 'react-dom/client';
// IBM Plex Sans (the interface) and IBM Plex Sans Condensed (titles, figures, the wordmark), bundled so no font is
// fetched from the internet
import '@fontsource/ibm-plex-sans/400.css';
import '@fontsource/ibm-plex-sans/500.css';
import '@fontsource/ibm-plex-sans/600.css';
import '@fontsource/ibm-plex-sans/700.css';
import '@fontsource/ibm-plex-sans-condensed/600.css';
import '@fontsource/ibm-plex-sans-condensed/700.css';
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
