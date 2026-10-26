import React from 'react';
import ReactDOM from 'react-dom/client';
// Roboto Condensed: a free stand-in for the Univers Condensed used on chiralityresearch.org, bundled so no
// font is fetched from the internet
import '@fontsource/roboto-condensed/300.css';
import '@fontsource/roboto-condensed/400.css';
import '@fontsource/roboto-condensed/700.css';
// IBM Plex Sans: the interface and reading face (bundled too)
import '@fontsource/ibm-plex-sans/400.css';
import '@fontsource/ibm-plex-sans/500.css';
import '@fontsource/ibm-plex-sans/600.css';
import './styles/tailwind.css';
import './styles/global.css';
import App from './App';

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
