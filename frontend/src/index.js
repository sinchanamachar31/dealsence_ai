import React from 'react';
import ReactDOM from 'react-dom/client';

const site = process.env.REACT_APP_SITE || 'community';
const App = site === 'social' ? require('./SocialApp').default
  : site === 'dealsense' ? require('./DealSenseApp').default
    : require('./App').default;

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
