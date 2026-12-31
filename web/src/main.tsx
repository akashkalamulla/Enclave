import '@fontsource-variable/inter/wght.css';
import '@fontsource-variable/jetbrains-mono/wght.css';
import '@fontsource-variable/space-grotesk/wght.css';
import './styles/index.css';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { ServerCard } from './shell/ServerCard';
import { Shell } from './shell/Shell';

const root = document.getElementById('root');
if (!root) throw new Error('index.html has no element with the id "root"');

createRoot(root).render(
  <StrictMode>
    <Shell trail="Vault › All files" title="All files">
      <ServerCard />
    </Shell>
  </StrictMode>,
);
