import { spawn } from 'node:child_process';
import path from 'node:path';

const root = process.cwd();
const backendDir = path.join(root, 'backend');
const frontendDir = path.join(root, 'frontend');
const pythonExe = path.join(backendDir, '.venv', 'Scripts', 'python.exe');

const backend = spawn(pythonExe, ['manage.py', 'runserver', '0.0.0.0:8000'], {
  cwd: backendDir,
  stdio: 'inherit',
});

const frontend = spawn('npm', ['run', 'dev'], {
  cwd: frontendDir,
  stdio: 'inherit',
  shell: true,
});

const shutdown = () => {
  backend.kill();
  frontend.kill();
  process.exit(0);
};

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
