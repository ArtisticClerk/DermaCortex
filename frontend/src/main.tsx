import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './index.css';

// Enhance <input type="checkbox" switch> with role="switch" + CSS pill fallback when native support is absent.
// (Avoids input-switch-polyfill's runtime fetch('./input-switch-polyfill.css'), which 404s under Vite bundling.)
if (!('switch' in HTMLInputElement.prototype)) {
  const applySwitchFallback = (root: ParentNode) => {
    root.querySelectorAll('input[type="checkbox"][switch]').forEach((el) => {
      if (el instanceof HTMLInputElement && el.dataset.switchFallback !== 'true') {
        el.dataset.switchFallback = 'true';
        el.setAttribute('role', 'switch');
      }
    });
  };
  applySwitchFallback(document);
  new MutationObserver((mutations) => {
    for (const m of mutations) {
      for (const node of m.addedNodes) {
        if (node instanceof Element) {
          if (node.matches('input[type="checkbox"][switch]')) {
            applySwitchFallback(node.parentNode ?? document);
          } else {
            applySwitchFallback(node);
          }
        }
      }
    }
  }).observe(document.documentElement, { childList: true, subtree: true });
}

const rootEl = document.getElementById('root');
if (!rootEl) {
  throw new Error('Root mount element #root not found.');
}

createRoot(rootEl).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
