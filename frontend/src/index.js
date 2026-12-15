import React from 'react';
import ReactDOM from 'react-dom/client';
import { platformMode } from './platformMode';

const dealSense = platformMode === 'core';
const title = dealSense ? 'DealSense AI' : 'Instagram · Fictional simulation';
document.title = title;
document.querySelector('meta[name="description"]')?.setAttribute('content', dealSense
  ? 'Discover and evaluate creators with DealSense AI.'
  : 'Browse fictional Instagram creators, posts, and reels.');
const favicon = document.createElement('link');
favicon.rel = 'icon';
favicon.href = (process.env.PUBLIC_URL || '') + (dealSense ? '/dealsense-mark.svg' : '/instagram.ico');
document.head.appendChild(favicon);

const entry = dealSense ? import('./DealSenseApp') : import('./InstagramApp');
entry.then(({ default: PlatformApp }) => {
  ReactDOM.createRoot(document.getElementById('root')).render(
    <React.StrictMode><PlatformApp /></React.StrictMode>
  );
});
